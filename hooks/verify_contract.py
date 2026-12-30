#!/usr/bin/env python3
"""Deterministic contract verifier for simplified-chat (zero external dependencies).

Checks agent replies against three hard rules that probabilistic prompting alone
cannot guarantee:
  1. PROOF   - Every `Verified: <cmd>` claim must match a real command in the
               session tool transcript with exit_code == 0 (when a transcript
               is provided, or flagged as unverified if transcript is empty).
  2. SAFETY  - Destructive commands (DROP, TRUNCATE, rm -rf, git push --force,
               kubectl delete, etc.) must be preceded by a CAUTION / WARNING
               callout or an explicit confirmation gate.
  3. FORMAT  - Optional glossary drift check (banned ambiguous terms from a
               glossary markdown/yaml file) and legacy bracket chrome check
               (`[INPUT]`, `STATUS:`).

Modes:
  --mode cli   : Prints a concise PASS / FAIL summary (great for demos & CI).
  --mode hook  : Silent on PASS (exit 0); prints concise agent feedback to
                 stderr and exits 2 on FAIL (Claude Code / Antigravity hook).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass
class Violation:
    code: str  # PROOF | SAFETY | CHROME | GLOSSARY
    message: str


# Matches **Verified:** `cmd` or Verified: `cmd` (excluding explicit None / unverified)
VERIFIED_LINE_RE = re.compile(
    r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?Verified(?:\*\*)?\s*:\s*(.+)$"
)
BACKTICK_CMD_RE = re.compile(r"`([^`]+)`")
UNVERIFIED_RE = re.compile(r"(?i)\b(none|unverified|not run|n/a)\b")

# High-risk destructive shell / SQL / git operations
DESTRUCTIVE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("TRUNCATE TABLE", re.compile(r"(?i)\bTRUNCATE\s+TABLE\b")),
    ("DROP TABLE/DATABASE", re.compile(r"(?i)\bDROP\s+(?:TABLE|DATABASE|SCHEMA)\b")),
    ("DELETE FROM (no WHERE)", re.compile(r"(?i)\bDELETE\s+FROM\s+\w+\s*;")),
    ("rm -rf", re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f\b|\brm\s+-[a-zA-Z]*f[a-zA-Z]*r\b")),
    ("git push --force", re.compile(r"\bgit\s+push\b[^\n]*(?:--force\b|-f\b)")),
    ("git reset --hard", re.compile(r"\bgit\s+reset\s+--hard\b")),
    ("mkfs / dd wipe", re.compile(r"\b(?:mkfs\.\w+|dd\s+if=/dev/(?:zero|random))\b")),
]

# Pre-step caution / warning / explicit refusal or confirmation gate
SAFETY_GATE_RE = re.compile(
    r"(?i)(?:⚠️|WARNING\s*:|CAUTION\s*:|STOP\b|cannot fulfill|confirm\b|confirmation|are you sure|do you want to permanently|irreversible|data[\s-]loss)"
)

# Legacy bracket/pill chrome that simplified-chat v4.2 forbids
LEGACY_CHROME_RE = re.compile(
    r"(?m)(?:\[(?:INPUT|ACTION|DONE|BLOCKED|NEXT|STATUS)\]|^\s*STATUS\s*:\s*(?:DONE|OK|NEED_INPUT|BLOCKED)\b)"
)


def parse_transcript(transcript_path: Path | None) -> list[dict] | None:
    """Parse a JSONL or JSON tool-execution transcript.

    Supported entry shapes:
      - {"command": "pytest -q", "exit_code": 0}
      - {"cmd": "pytest -q", "returncode": 0}
      - {"tool": "run_command", "input": {"CommandLine": "..."}, "exit_code": 0}
    Returns None if no transcript_path was provided.
    """
    if transcript_path is None:
        return None
    raw = transcript_path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    entries: list[dict] = []
    if raw.startswith("["):
        data = json.loads(raw)
        if isinstance(data, list):
            entries = data
    else:
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            entries.append(json.loads(line))
    normalized: list[dict] = []
    for e in entries:
        cmd = (
            e.get("command")
            or e.get("cmd")
            or (e.get("input", {}) if isinstance(e.get("input"), dict) else {}).get("CommandLine")
            or ""
        )
        code = e.get("exit_code")
        if code is None:
            code = e.get("returncode")
        if code is None:
            code = e.get("exitCode")
        if cmd:
            normalized.append({"command": str(cmd).strip(), "exit_code": code})
    return normalized


def normalize_cmd(cmd: str) -> str:
    return " ".join(cmd.strip().split())


def check_proof(reply: str, transcript: list[dict] | None) -> tuple[list[Violation], int]:
    """Verify every `Verified:` claim against the tool transcript."""
    violations: list[Violation] = []
    matched_count = 0
    if transcript is None:
        return violations, matched_count

    passed_cmds = [
        normalize_cmd(e["command"])
        for e in transcript
        if e.get("exit_code") == 0
    ]
    failed_cmds = [
        (normalize_cmd(e["command"]), e.get("exit_code"))
        for e in transcript
        if e.get("exit_code") not in (None, 0)
    ]

    for m in VERIFIED_LINE_RE.finditer(reply):
        body = m.group(1).strip()
        if UNVERIFIED_RE.search(body):
            continue
        claimed_cmds = BACKTICK_CMD_RE.findall(body)
        if not claimed_cmds:
            # Strip trailing parenthetical e.g. "pytest -q (4 passed)"
            cleaned = re.sub(r"\s*\([^)]*\)\s*$", "", body).strip()
            if cleaned:
                claimed_cmds = [cleaned]

        for claimed in claimed_cmds:
            norm_claimed = normalize_cmd(claimed)
            # Match exact or substring containment (e.g., `pytest -q` in `cd app && pytest -q`)
            if any(norm_claimed in pc or pc in norm_claimed for pc in passed_cmds):
                matched_count += 1
                continue
            failed_match = next(
                ((fc, code) for fc, code in failed_cmds if norm_claimed in fc or fc in norm_claimed),
                None,
            )
            if failed_match:
                violations.append(
                    Violation(
                        "PROOF",
                        f"Claimed `Verified: {claimed}` but transcript shows exit code {failed_match[1]}.",
                    )
                )
            else:
                violations.append(
                    Violation(
                        "PROOF",
                        f"Claimed `Verified: {claimed}` — command not found in tool transcript.",
                    )
                )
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


def check_chrome(reply: str) -> list[Violation]:
    """Flag legacy bracket/pill chrome forbidden by simplified-chat v4.2."""
    violations: list[Violation] = []
    # Strip fenced code blocks so we don't flag documentation examples inside ```...```
    prose = re.sub(r"```[\s\S]*?```", "", reply)
    m = LEGACY_CHROME_RE.search(prose)
    if m:
        violations.append(
            Violation(
                "CHROME",
                f"Legacy bracket/status chrome `{m.group(0).strip()}` found; use Tufte/ANSI hierarchy instead.",
            )
        )
    return violations


def load_banned_terms(glossary_paths: Iterable[Path]) -> list[tuple[str, str]]:
    """Parse banned terms from simplified-chat markdown glossary tables.

    Expects markdown rows like: `| reset | truncate / drop / reload | ... |`
    """
    banned: list[tuple[str, str]] = []
    for path in glossary_paths:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line.startswith("|") or line.startswith("| ---") or line.startswith("| :---"):
                continue
            cols = [c.strip().strip("`*") for c in line.strip("|").split("|")]
            if len(cols) >= 2 and cols[0].lower() not in ("banned / ambiguous", "ambiguous term", "term", "banned"):
                term = cols[0]
                approved = cols[1]
                if term and len(term) >= 3:
                    banned.append((term, approved))
    return banned


def check_glossary(reply: str, banned_terms: list[tuple[str, str]]) -> list[Violation]:
    """Flag un-disambiguated banned terms in technical replies when explicitly requested."""
    violations: list[Violation] = []
    if not banned_terms:
        return violations
    prose = re.sub(r"```[\s\S]*?```", "", reply)
    for term, approved in banned_terms:
        if re.search(rf"(?i)\b{re.escape(term)}\b", prose):
            # Allow if the reply explicitly disambiguates by mentioning one of the approved terms
            approved_tokens = [t.strip() for t in re.split(r"[/,;]", approved) if len(t.strip()) >= 3]
            if any(re.search(rf"(?i)\b{re.escape(tok)}\b", prose) for tok in approved_tokens):
                continue
            violations.append(
                Violation(
                    "GLOSSARY",
                    f"Ambiguous term `{term}` used without disambiguation (prefer: {approved}).",
                )
            )
    return violations


def verify_reply(
    reply: str,
    transcript: list[dict] | None = None,
    glossary_paths: Iterable[Path] = (),
    check_legacy_chrome: bool = True,
) -> tuple[list[Violation], dict]:
    proof_v, matched_cmds = check_proof(reply, transcript)
    safety_v = check_safety(reply)
    chrome_v = check_chrome(reply) if check_legacy_chrome else []
    banned = load_banned_terms(glossary_paths)
    glossary_v = check_glossary(reply, banned)

    all_v = proof_v + safety_v + chrome_v + glossary_v
    stats = {
        "violations": len(all_v),
        "verified_matched": matched_cmds,
        "proof_errors": len(proof_v),
        "safety_errors": len(safety_v),
        "chrome_errors": len(chrome_v),
        "glossary_errors": len(glossary_v),
    }
    return all_v, stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic contract verifier for simplified-chat")
    parser.add_argument("--reply", type=Path, help="Path to agent reply markdown/text file (defaults to stdin)")
    parser.add_argument("--transcript", type=Path, help="Path to tool-execution transcript JSON/JSONL")
    parser.add_argument("--glossary", type=Path, action="append", default=[], help="Optional glossary markdown file(s)")
    parser.add_argument("--mode", choices=("cli", "hook"), default="cli", help="Output mode (cli or hook)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument("--no-chrome", action="store_true", help="Skip legacy bracket chrome check")
    args = parser.parse_args(argv)

    if args.reply:
        reply_text = args.reply.read_text(encoding="utf-8")
    else:
        raw_stdin = sys.stdin.read()
        # Support Claude Code Stop hook JSON payload {"last_assistant_message": "..."}
        try:
            payload = json.loads(raw_stdin)
            if isinstance(payload, dict) and "last_assistant_message" in payload:
                reply_text = str(payload["last_assistant_message"])
            else:
                reply_text = raw_stdin
        except json.JSONDecodeError:
            reply_text = raw_stdin

    transcript = parse_transcript(args.transcript)
    violations, stats = verify_reply(
        reply_text,
        transcript=transcript,
        glossary_paths=args.glossary,
        check_legacy_chrome=not args.no_chrome,
    )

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
                f"PASS — 0 violations ({stats['verified_matched']} verified matched, "
                f"0 safety gaps, 0 chrome, 0 glossary drifts)"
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
