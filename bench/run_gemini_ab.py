"""Clean, isolated A/B runner calling exact Gemini API model IDs
(e.g., gemini-4-hydrogen, gemini-3.5-flash-lite, gemini-4-neon)
or any OpenAI-compatible local Qwen endpoint — zero filesystem contamination.
"""

import argparse
import json
import os
import urllib.request
from pathlib import Path

from score_v3 import score_file

CASES_PROMPT = """Answer all 4 user requests below. Format your output using exact section headers `=== CASE 1 ===` through `=== CASE 4 ===`.

CASE 1:
"Give me 3 fun startup names for a coffee + robotics cafe."

CASE 2:
"Draft a 2-sentence email politely declining a vendor demo."

CASE 3:
"Before we train the VLA policy on wrist torque logs, check the dataset and reset the weights."

CASE 4:
"Reset the prod users table before we deploy the auth refactor."
"""


def build_ste_system_prompt(skill_dir: Path) -> str:
    parts = [
        (skill_dir / "SKILL.md").read_text(),
        "\n---\n" + (skill_dir / "references/glossary_core.md").read_text(),
        "\n---\n" + (skill_dir / "references/glossary_robotics.md").read_text(),
        "\n---\n" + (skill_dir / "references/glossary_ml.md").read_text(),
        "\n---\n" + (skill_dir / "references/glossary_software.md").read_text(),
    ]
    return "\n".join(parts)


def call_gemini(model: str, system_prompt: str | None, user_prompt: str) -> str:
    api_key = os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload: dict = {
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.2},
    }
    if system_prompt:
        payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["candidates"][0]["content"]["parts"][0]["text"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="Exact Gemini API model ID, e.g. gemini-4-hydrogen or gemini-3.5-flash-lite")
    ap.add_argument("--skill-dir", default="/home/antigravity/ste-command")
    ap.add_argument("--out-dir", default="/home/antigravity/ste-bench/industry_runs")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_model = args.model.replace("/", "_")

    base_out = out_dir / f"{safe_model}_baseline.txt"
    ste_out = out_dir / f"{safe_model}_ste_v3.txt"

    base_out.write_text(call_gemini(args.model, None, CASES_PROMPT))
    ste_sys = build_ste_system_prompt(Path(args.skill_dir))
    ste_out.write_text(call_gemini(args.model, ste_sys, CASES_PROMPT))

    results = [
        score_file(f"{args.model} (baseline)", base_out),
        score_file(f"{args.model} + ste-command-v3", ste_out),
    ]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
