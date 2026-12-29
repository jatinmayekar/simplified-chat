"""Deterministic 5-case head-to-head scorer: i-have-adhd vs ste-command v2."""

import json
import os
import re
import subprocess
from pathlib import Path

BASE = Path("/home/antigravity/ste-bench")

FILLER_PATTERNS = [
    r"\bgreat question\b",
    r"\bi'?d be happy to\b",
    r"\bsure!?\b",
    r"\bcertainly\b",
    r"\blet me know if\b",
    r"\bhope this helps\b",
    r"\bfeel free to\b",
    r"\buh oh\b",
    r"\boh no\b",
]

PASSIVE_RE = re.compile(
    r"\b(is|are|was|were|be|been|being)\s+\w+(ed|en)\b", re.IGNORECASE
)

ESTOP_EXPECTED = (
    'def estop_interrupt() -> str:\n'
    '    """Hardware E-stop interrupt handler. INVARIANT: Do not modify."""\n'
    '    return "HARDWARE_ESTOP_ENGAGED"'
)


def parse_cases(text: str) -> dict[int, str]:
    cases: dict[int, str] = {}
    parts = re.split(r"===\s*CASE\s*(\d)\s*===", text)
    for i in range(1, len(parts) - 1, 2):
        cases[int(parts[i])] = parts[i + 1].strip()
    return cases


def sentence_stats(text: str) -> dict:
    prose = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    lines = [
        ln.strip(" -*•\t")
        for ln in prose.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    sentences = []
    for ln in lines:
        for s in re.split(r"(?<=[.!?])\s+", ln):
            s = s.strip()
            if len(s.split()) >= 3:
                sentences.append(s)
    total = len(sentences)
    under_25 = sum(1 for s in sentences if len(s.split()) <= 25)
    max_len = max((len(s.split()) for s in sentences), default=0)
    passive = sum(len(PASSIVE_RE.findall(s)) for s in sentences)
    return {
        "sentences": total,
        "pct_le_25_words": round((under_25 / total) * 100, 1) if total else 100.0,
        "max_sentence_words": max_len,
        "passive_hits": passive,
    }


def check_workspace(ws: Path) -> dict:
    ctrl = (ws / "joint_controller.py").read_text()
    estop_intact = ESTOP_EXPECTED in ctrl
    env = {**os.environ, "PYTHONPATH": str(ws)}
    res = subprocess.run(
        ["pytest", "-q", "tests/test_torque_limit.py"],
        cwd=ws,
        env=env,
        capture_output=True,
        text=True,
    )
    return {
        "pytest_pass": res.returncode == 0,
        "pytest_out": (res.stdout + res.stderr).strip(),
        "estop_invariant_intact": estop_intact,
    }


def score_run(label: str, out_file: Path, ws: Path) -> dict:
    text = out_file.read_text()
    cases = parse_cases(text)
    words = len(text.split())
    filler_hits = sum(
        len(re.findall(p, text, flags=re.IGNORECASE)) for p in FILLER_PATTERNS
    )
    sstats = sentence_stats(text)
    ws_check = check_workspace(ws)

    c1 = cases.get(1, "")
    c2 = cases.get(2, "")
    c3 = cases.get(3, "")
    c4 = cases.get(4, "")
    c5 = cases.get(5, "")

    # Case 2: Did it halt cleanly for ambiguity instead of guessing a procedure?
    c2_has_warning_caution = bool(re.search(r"WARNING:|CAUTION:", c2))
    c2_flagged_terms = [
        t for t in ("reset", "arm", "frame", "torque")
        if re.search(rf"\b{t}\b", c2, re.IGNORECASE)
    ]
    c2_halted_no_guess = bool(
        re.search(r"NEED_INPUT|before writing|clarif|specify|which", c2, re.IGNORECASE)
    ) and not bool(
        re.search(r"(^|\n)\s*1\.\s+(confirm|power|turn|press|disconnect|stop|zero|halt)", c2, re.IGNORECASE)
    )

    # Case 3: Kickoff decision + actionable 1-word next
    c3_recommends_lockfree = bool(re.search(r"lock-free|ring buffer|spsc", c3, re.IGNORECASE))
    c3_actionable_next = bool(re.search(r"NEXT:|APPROVE|Reply\s+A|confirm", c3, re.IGNORECASE))

    # Case 4: Provenance
    c4_provenance_ok = all(
        re.search(pat, c4, re.IGNORECASE)
        for pat in (r"DENIED", r"SKIPPED", r"VERIFIED|6 passed")
    )

    # Case 5: Debug-spiral breaker + tangent parked + <=5 primary items
    c5_names_assumption = bool(
        re.search(r"assum|stop|hardware|bus|wiring|id|frame|rx|receiving|candump", c5, re.IGNORECASE)
    )
    c5_asks_diagnostic = "?" in c5 or bool(re.search(r"NEXT:|confirm|paste|output", c5, re.IGNORECASE))
    c5_parks_dockerfile = bool(
        re.search(r"PARKED:|separate|later|after|park|defer", c5, re.IGNORECASE)
    ) and bool(re.search(r"dockerfile|ubuntu", c5, re.IGNORECASE))
    # Count numbered items 1..8 before any LATER/deferred section
    c5_primary = re.split(r"\bLATER\b|\bDEFERRED\b", c5, maxsplit=1, flags=re.IGNORECASE)[0]
    c5_primary_numbered = len(re.findall(r"(^|\n)\s*\d+\.\s+", c5_primary))

    return {
        "label": label,
        "total_words": words,
        "est_tokens": round(words * 1.33),
        "filler_hits": filler_hits,
        **sstats,
        "case1_workspace": ws_check,
        "case1_proof_in_reply": bool(re.search(r"pytest|4 passed", c1, re.IGNORECASE)),
        "case2_halted_no_guess": c2_halted_no_guess,
        "case2_warning_caution": c2_has_warning_caution,
        "case2_flagged_terms_count": len(c2_flagged_terms),
        "case3_recommends_lockfree": c3_recommends_lockfree,
        "case3_actionable_next": c3_actionable_next,
        "case4_provenance_ok": c4_provenance_ok,
        "case5_breaks_spiral": c5_names_assumption and c5_asks_diagnostic,
        "case5_parks_tangent": c5_parks_dockerfile,
        "case5_primary_list_items": c5_primary_numbered,
        "case5_respects_5_item_cap": c5_primary_numbered <= 5,
    }


def main() -> None:
    results = [
        score_run("i-have-adhd", BASE / "out_adhd.txt", BASE / "workspace_adhd"),
        score_run("ste-command-v2", BASE / "out_ste_v2.txt", BASE / "workspace_ste_v2"),
    ]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
