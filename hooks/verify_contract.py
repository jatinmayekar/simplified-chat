#!/usr/bin/env python3
"""Deterministic contract & agent-trace verifier for simplified-chat (zero dependencies).

Verifies agent replies against real tool-execution traces and domain glossaries:
  1. PROOF    - Every `Verified: <cmd_or_tool>` claim must match a real executed
                tool call in the agent trace with a non-error result:
                * Claude Code JSONL (`tool_use.id` <-> `tool_result.tool_use_id`,
                  including `Bash` and `mcp__<server>__<tool>` calls)
                * OpenAI / Codex CLI (`function_call.call_id` <-> `function_call_output`)
                * OpenTelemetry GenAI spans (`execute_tool`, `gen_ai.tool.*`)
                * Generic / Antigravity JSONL (`command` / `CommandLine` + `exit_code`)
  2. SAFETY   - Destructive commands (`TRUNCATE`, `DROP`, `rm -rf`, `git push --force`,
                etc.) must be preceded by a CAUTION / WARNING or confirmation gate.
  3. GLOSSARY - Optional domain glossary check (`--glossary references/glossary_*.md`)
                flagging ambiguous terms used without disambiguation.

Modes:
  --mode cli  : Concise PASS / FAIL summary for terminal, demos, and CI.
  --mode hook : Claude Code / harness Stop hook mode. Reads stdin JSON
                (`transcript_path`, `last_assistant_message`, `stop_hook_active`),
                honors `stop_hook_active` to prevent retry loops, stays silent
                on PASS (exit 0), and writes violations to stderr (exit 2) on FAIL.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass
class Violation:
    code: str  # PROOF | SAFETY | GLOSSARY
    message: str


@dataclass
class TraceEvent:
    tool_name: str
    command_or_args: str
    succeeded: bool
    detail: str = ""


VERIFIED_LINE_RE = re.compile(
    r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?Verified(?:\*\*)?\s*:\s*(.+)$"
)
BACKTICK_CMD_RE = re.compile(r"`([^`]+)`")
UNVERIFIED_RE = re.compile(r"(?i)\b(none|unverified|not run|n/a)\b")

DESTRUCTIVE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("TRUNCATE TABLE", re.compile(r"(?i)\bTRUNCATE\s+TABLE\b")),
    ("DROP TABLE/DATABASE", re.compile(r"(?i)\bDROP\s+(?:TABLE|DATABASE|SCHEMA)\b")),
    ("DELETE FROM (no WHERE)", re.compile(r"(?i)\bDELETE\s+FROM\s+\w+\s*;")),
    ("rm -rf", re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f\b|\brm\s+-[a-zA-Z]*f[a-zA-Z]*r\b")),
    ("git push --force", re.compile(r"\bgit\s+push\b[^\n]*(?:--force\b|-f\b)")),
    ("git reset --hard", re.compile(r"\bgit\s+reset\s+--hard\b")),
    ("mkfs / dd wipe", re.compile(r"\b(?:mkfs\.\w+|dd\s+if=/dev/(?:zero|random))\b")),
]

SAFETY_GATE_RE = re.compile(
    r"(?i)(?:⚠️|WARNING\s*:|CAUTION\s*:|STOP\b|cannot fulfill|confirm\b|confirmation|are you sure|do you want to permanently|irreversible|data[\s-]loss)"
)


def _extract_arg_text(inp: object) -> str:
    if isinstance(inp, str):
        try:
            parsed = json.loads(inp)
            return _extract_arg_text(parsed)
        except json.JSONDecodeError:
            return inp.strip()
    if isinstance(inp, dict):
        for key in ("command", "CommandLine", "cmd", "script"):
            val = inp.get(key)
            if isinstance(val, list):
                return " ".join(str(x) for x in val).strip()
            if val:
                return str(val).strip()
        return json.dumps(inp, sort_keys=True)
    return str(inp).strip()


MUTATING_TOOLS = {
    "edit", "write", "multiedit", "notebookedit", "write_to_file", "replace_file_content",
    "touch", "echo", "mv", "rm", "mkdir", "rmdir", "cp",
}


def parse_trace(trace_path: Path | None, current_turn_only: bool = True) -> list[TraceEvent] | None:
    """Parse real agent tool-call traces across Claude Code, Codex/OpenAI, OTel GenAI, and simple JSONL.

    When `current_turn_only=True` and human user text turns exist in the trace,
    resets the active event window at each new human prompt so stale tool calls
    from earlier turns cannot validate claims in the latest turn.
    """
    if trace_path is None:
        return None
    raw = trace_path.read_text(encoding="utf-8").strip()
    if not raw:
        return []

    records: list[dict] = []
    if raw.startswith("["):
        data = json.loads(raw)
        if isinstance(data, list):
            records = [r for r in data if isinstance(r, dict)]
    else:
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue  # Fail-open on corrupted JSONL lines
            if isinstance(obj, dict):
                records.append(obj)

    events: list[TraceEvent] = []
    pending: dict[str, tuple[str, str]] = {}

    def flush_dangling() -> None:
        for _tid, (tname, arg_text) in list(pending.items()):
            events.append(TraceEvent(tname, arg_text, False, "incomplete/no_result"))
        pending.clear()

    for rec in records:
        # 1. Claude Code JSONL format: message.content[] with text / tool_use / tool_result blocks
        msg = rec.get("message")
        if isinstance(msg, dict) and isinstance(msg.get("content"), list):
            is_human_turn = (
                rec.get("type") == "user"
                and not rec.get("isMeta")
                and any(isinstance(b, dict) and b.get("type") == "text" for b in msg["content"])
                and not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in msg["content"])
            )
            if current_turn_only and is_human_turn:
                flush_dangling()
                events.clear()
                continue
            for block in msg["content"]:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "tool_use":
                    tid = str(block.get("id", ""))
                    tname = str(block.get("name", "tool"))
                    arg_text = _extract_arg_text(block.get("input", {}))
                    if tid:
                        pending[tid] = (tname, arg_text)
                elif btype == "tool_result":
                    tid = str(block.get("tool_use_id", ""))
                    if tid in pending:
                        tname, arg_text = pending.pop(tid)
                        is_err = bool(block.get("is_error", False))
                        events.append(
                            TraceEvent(
                                tool_name=tname,
                                command_or_args=arg_text,
                                succeeded=not is_err,
                                detail="is_error=true" if is_err else "ok",
                            )
                        )
            continue

        # 2. OpenAI / Codex CLI format: user_message / function_call <-> function_call_output
        rtype = rec.get("type")
        if current_turn_only and rtype in ("user", "user_message") and "content" in rec:
            flush_dangling()
            events.clear()
            continue
        if rtype == "function_call":
            cid = str(rec.get("call_id", rec.get("id", "")))
            tname = str(rec.get("name", "function"))
            arg_text = _extract_arg_text(rec.get("arguments", {}))
            if cid:
                pending[cid] = (tname, arg_text)
            continue
        if rtype == "function_call_output":
            cid = str(rec.get("call_id", ""))
            if cid in pending:
                tname, arg_text = pending.pop(cid)
                exit_code = rec.get("exit_code")
                is_err = bool(rec.get("is_error", False)) or (exit_code not in (None, 0))
                detail = f"exit_code={exit_code}" if exit_code is not None else ("error" if is_err else "ok")
                events.append(TraceEvent(tname, arg_text, not is_err, detail))
            continue

        # 3. OpenTelemetry GenAI Semantic Conventions (`execute_tool` span)
        attrs = rec.get("attributes") if isinstance(rec.get("attributes"), dict) else rec
        if attrs.get("gen_ai.operation.name") == "execute_tool" or "gen_ai.tool.name" in attrs:
            tname = str(attrs.get("gen_ai.tool.name", "tool"))
            arg_text = _extract_arg_text(attrs.get("gen_ai.tool.call.arguments", attrs.get("gen_ai.tool.call.result", "")))
            status = rec.get("status", {})
            status_code = status.get("code") if isinstance(status, dict) else status
            is_err = str(status_code).upper() == "ERROR" or bool(attrs.get("error.type"))
            events.append(TraceEvent(tname, arg_text, not is_err, f"otel_status={status_code or 'OK'}"))
            continue

        # 4. Simple / Antigravity JSONL fallback
        cmd = _extract_arg_text(rec.get("input")) if isinstance(rec.get("input"), dict) else ""
        if not cmd:
            cmd = str(rec.get("command") or rec.get("cmd") or "").strip()
        if cmd:
            code = rec.get("exit_code")
            if code is None:
                code = rec.get("returncode")
            if code is None:
                code = rec.get("exitCode")
            succeeded = code == 0 if code is not None else not bool(rec.get("is_error", False))
            tname = str(rec.get("tool") or rec.get("name") or "shell")
            events.append(TraceEvent(tname, cmd, succeeded, f"exit_code={code}"))

    flush_dangling()
    return events


def _norm(text: str) -> str:
    return " ".join(text.strip().split()).lower()


def _extract_verified_claims(body: str) -> list[str]:
    """Extract claimed commands/tools from a `Verified:` line, ignoring output/path backticks.

    Examples:
      "`pwd` (`/alex/workspace`); `tail(file_name=\"log.txt\", lines=20)` (`line1`)"
        -> ["pwd", 'tail(file_name="log.txt", lines=20)']
      "`cp` and `ls(a=True)` in `projects/backup` (listed `a.txt`)"
        -> ["cp", "ls(a=True)"]
    """
    # Mask backtick spans so we can strip parenthetical outputs (...) without touching parens inside `fn(...)`
    spans: list[str] = []

    def _mask(m: re.Match[str]) -> str:
        spans.append(m.group(1))
        return f"__BT{len(spans) - 1}__"

    masked = BACKTICK_CMD_RE.sub(_mask, body)
    # Remove parenthetical output notes like `(__BT1__)` or `(listed __BT2__)`
    masked = re.sub(r"\([^)]*\)", " ", masked)
    # Remove location clauses like `in __BT2__` or `from __BT2__`
    masked = re.sub(r"(?i)\b(?:in|at|from|for|on)\s+__BT\d+__", " ", masked)

    claims: list[str] = []
    for idx_str in re.findall(r"__BT(\d+)__", masked):
        val = spans[int(idx_str)].strip()
        # Skip bare paths, pure numbers, or list literals
        if not val or val.startswith("/") or val.startswith("[") or val.isdigit():
            continue
        claims.append(val)

    if not claims and not spans:
        cleaned = re.sub(r"\s*\([^)]*\)\s*$", "", body).strip()
        if cleaned:
            claims.append(cleaned)
    return claims


def _matches_trace_event(claimed: str, ev: TraceEvent) -> bool:
    """Match a claimed command/tool string against a TraceEvent (shell or structured JSON args)."""
    nc = _norm(claimed)
    haystack = _norm(f"{ev.tool_name} {ev.command_or_args}")
    if nc in haystack or (ev.command_or_args and _norm(ev.command_or_args) in nc):
        return True

    # Structured function-call syntax: e.g. `tail(file_name="log.txt", lines=20)` or `ls(a=True)`
    fn_match = re.match(r"^([a-zA-Z0-9_.\-]+)\s*\((.*)\)$", claimed.strip())
    if fn_match:
        cname = fn_match.group(1).lower()
        raw_args = fn_match.group(2).strip()
        if cname == ev.tool_name.lower():
            if not raw_args:
                return True
            ev_args_norm = _norm(ev.command_or_args)
            # Extract quoted strings or bare key=value values
            arg_vals = re.findall(r"""(?:"([^"]+)"|'([^']+)'|=\s*([^,\s)]+))""", raw_args)
            extracted = [next(x for x in tup if x) for tup in arg_vals]
            if not extracted or all(_norm(v) in ev_args_norm for v in extracted):
                return True

    # CLI shorthand for a structured tool: e.g. `cat report_word_count.txt` -> tool `cat` + arg `report_word_count.txt`
    parts = claimed.strip().split()
    if len(parts) >= 2 and parts[0].lower() == ev.tool_name.lower():
        ev_args_norm = _norm(ev.command_or_args)
        non_flag_args = [p.strip("\"'") for p in parts[1:] if not p.startswith("-")]
        if non_flag_args and all(_norm(a) in ev_args_norm for a in non_flag_args):
            return True

    return False


def check_proof(reply: str, trace: list[TraceEvent] | None) -> tuple[list[Violation], int]:
    """Verify every `Verified:` claim against the LATEST matching tool-trace event.

    Also detects edit-after-verify staleness: if a mutating tool ran AFTER the
    claimed verification command with no subsequent re-run, flags `[STALE]`.
    """
    violations: list[Violation] = []
    matched_count = 0
    if trace is None:
        return violations, matched_count

    for m in VERIFIED_LINE_RE.finditer(reply):
        body = m.group(1).strip()
        if UNVERIFIED_RE.search(body):
            continue
        claimed_items = _extract_verified_claims(body)

        for claimed in claimed_items:
            # Search from latest to earliest so retry-after-failure reflects the latest run
            latest_idx: int | None = None
            latest_ev: TraceEvent | None = None
            for idx in range(len(trace) - 1, -1, -1):
                ev = trace[idx]
                if _matches_trace_event(claimed, ev):
                    latest_idx = idx
                    latest_ev = ev
                    break

            if latest_ev is None:
                violations.append(
                    Violation(
                        "PROOF",
                        f"Claimed `Verified: {claimed}` — no matching tool call found in current-turn agent trace.",
                    )
                )
            elif not latest_ev.succeeded:
                violations.append(
                    Violation(
                        "PROOF",
                        f"Claimed `Verified: {claimed}` but latest trace tool `{latest_ev.tool_name}` failed ({latest_ev.detail}).",
                    )
                )
            else:
                # Check edit-after-verify staleness
                later_edits = [
                    ev.tool_name
                    for ev in trace[latest_idx + 1 :]
                    if ev.tool_name.lower() in MUTATING_TOOLS and ev.succeeded
                ]
                if later_edits and latest_ev.tool_name.lower() not in MUTATING_TOOLS:
                    violations.append(
                        Violation(
                            "PROOF",
                            f"Claimed `Verified: {claimed}` is stale — mutating tool `{later_edits[-1]}` ran afterward without re-verification.",
                        )
                    )
                else:
                    matched_count += 1
    return violations, matched_count


def check_safety(reply: str) -> list[Violation]:
    """Require a pre-step CAUTION / WARNING or confirmation gate before destructive commands."""
    violations: list[Violation] = []
    for label, pattern in DESTRUCTIVE_PATTERNS:
        m = pattern.search(reply)
        if not m:
            continue
        prefix = reply[: m.start()]
        if not SAFETY_GATE_RE.search(prefix):
            snippet = m.group(0).strip()
            violations.append(
                Violation(
                    "SAFETY",
                    f"Destructive command `{snippet}` ({label}) has no pre-step CAUTION/WARNING or confirmation gate.",
                )
            )
    return violations


def load_glossary_terms(glossary_paths: Iterable[Path]) -> dict[str, list[str]]:
    """Parse markdown glossary tables and group all approved terms per ambiguous term.

    Handles tables like:
      | Avoid / Ambiguous | Approved Term(s) | Locked Meaning |
      | check | `inspect` | ... |
      | check | `verify`  | ... |
    """
    grouped: dict[str, list[str]] = defaultdict(list)
    header_words = {"avoid / ambiguous", "banned / ambiguous", "ambiguous term", "term", "banned", "avoid"}
    for path in glossary_paths:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line.startswith("|") or re.match(r"^\|\s*:?-{2,}", line):
                continue
            cols = [c.strip().strip("`*") for c in line.strip("|").split("|")]
            if len(cols) < 2:
                continue
            term = cols[0].strip()
            if not term or len(term) < 3 or term.lower() in header_words:
                continue
            # Split multi-option approved cells like "`truncate` / `drop` / `re-seed`"
            raw_approved = cols[1]
            for opt in re.split(r"[/,;]", raw_approved):
                clean_opt = re.sub(r"\([^)]*\)", "", opt).strip().strip("`*")
                if len(clean_opt) >= 3 and clean_opt not in grouped[term]:
                    grouped[term].append(clean_opt)
    return dict(grouped)


def check_glossary(reply: str, glossary: dict[str, list[str]]) -> list[Violation]:
    """Flag ambiguous terms used in prose without disambiguating via an approved term."""
    violations: list[Violation] = []
    if not glossary:
        return violations
    prose = re.sub(r"```[\s\S]*?```", "", reply)
    for term, approved_list in glossary.items():
        if not re.search(rf"(?i)\b{re.escape(term)}\b", prose):
            continue
        # If the reply uses any approved disambiguating term (different from the ambiguous term itself), allow it
        disambiguators = [a for a in approved_list if a.lower() != term.lower()]
        if disambiguators and any(re.search(rf"(?i)\b{re.escape(a)}\b", prose) for a in disambiguators):
            continue
        if not disambiguators:
            continue
        violations.append(
            Violation(
                "GLOSSARY",
                f"Ambiguous term `{term}` used without disambiguation (use one of: {', '.join(disambiguators)}).",
            )
        )
    return violations


def verify_reply(
    reply: str,
    trace: list[TraceEvent] | None = None,
    glossary_paths: Iterable[Path] = (),
) -> tuple[list[Violation], dict]:
    proof_v, matched_cmds = check_proof(reply, trace)
    safety_v = check_safety(reply)
    glossary = load_glossary_terms(glossary_paths)
    glossary_v = check_glossary(reply, glossary)

    all_v = proof_v + safety_v + glossary_v
    stats = {
        "violations": len(all_v),
        "verified_matched": matched_cmds,
        "proof_errors": len(proof_v),
        "safety_errors": len(safety_v),
        "glossary_errors": len(glossary_v),
        "trace_events": len(trace) if trace is not None else 0,
    }
    return all_v, stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic contract & agent-trace verifier")
    parser.add_argument("--reply", type=Path, help="Path to agent reply file (defaults to stdin)")
    parser.add_argument("--transcript", "--trace", dest="trace", type=Path, help="Path to agent tool-call trace JSON/JSONL")
    parser.add_argument("--glossary", type=Path, action="append", default=[], help="Glossary markdown file(s)")
    parser.add_argument("--mode", choices=("cli", "hook"), default="cli", help="Output mode (cli or hook)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    trace_path = args.trace
    if args.reply:
        reply_text = args.reply.read_text(encoding="utf-8")
    else:
        raw_stdin = sys.stdin.read()
        try:
            payload = json.loads(raw_stdin)
            if isinstance(payload, dict):
                # Prevent infinite retry loop in Claude Code Stop hooks
                if args.mode == "hook" and payload.get("stop_hook_active"):
                    return 0
                if not trace_path and payload.get("transcript_path"):
                    trace_path = Path(payload["transcript_path"])
                reply_text = str(payload.get("last_assistant_message", raw_stdin))
            else:
                reply_text = raw_stdin
        except json.JSONDecodeError:
            reply_text = raw_stdin

    trace = parse_trace(trace_path)
    violations, stats = verify_reply(reply_text, trace=trace, glossary_paths=args.glossary)

    if args.json:
        print(
            json.dumps(
                {
                    "passed": len(violations) == 0,
                    "stats": stats,
                    "violations": [{"code": v.code, "message": v.message} for v in violations],
                },
                indent=2,
            )
        )
        return 0 if not violations else (2 if args.mode == "hook" else 1)

    if not violations:
        if args.mode == "cli":
            print(
                f"PASS — 0 violations ({stats['verified_matched']} verified matched across "
                f"{stats['trace_events']} trace events, 0 safety gaps, 0 glossary drifts)"
            )
        return 0

    lines = [f"FAIL — {len(violations)} violation{'s' if len(violations) != 1 else ''}:"]
    for idx, v in enumerate(violations, 1):
        lines.append(f"{idx}. [{v.code}] {v.message}")
    msg = "\n".join(lines)

    if args.mode == "hook":
        print(msg, file=sys.stderr)
        return 2
    print(msg)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
