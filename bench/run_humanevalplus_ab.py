"""Official EvalPlus HumanEval+ (20-problem hard slice: HumanEval/100..119)
A/B Benchmark: Baseline vs. ste-command v3 on exact Gemini API models.
Measures: pass@1 (official EvalPlus tests), exact API output tokens, latency, and prose overhead.
"""

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

SKILL_DIR = Path("/home/antigravity/ste-command")
OUT_DIR = Path("/home/antigravity/ste-bench/industry_runs")


def fetch_humanevalplus(offset: int = 100, length: int = 20) -> list[dict]:
    url = (
        f"https://datasets-server.huggingface.co/rows"
        f"?dataset=evalplus/humanevalplus&config=default&split=test"
        f"&offset={offset}&length={length}"
    )
    with urllib.request.urlopen(url, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return [r["row"] for r in data["rows"]]


def load_ste_system_prompt() -> str:
    return "\n\n---\n\n".join(
        [
            (SKILL_DIR / "SKILL.md").read_text(),
            (SKILL_DIR / "references/glossary_core.md").read_text(),
            (SKILL_DIR / "references/glossary_software.md").read_text(),
        ]
    )


def call_gemini(model: str, system_prompt: str | None, user_prompt: str) -> dict:
    api_key = os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload: dict = {
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.0},
    }
    if system_prompt:
        payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise
    elapsed_ms = round((time.perf_counter() - t0) * 1000)
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    usage = data.get("usageMetadata", {})
    return {
        "text": text,
        "output_tokens": usage.get("candidatesTokenCount", 0),
        "thought_tokens": usage.get("thoughtsTokenCount", 0),
        "elapsed_ms": elapsed_ms,
    }


def extract_python_code(text: str, prompt_stub: str, entry_point: str) -> str:
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, flags=re.DOTALL)
    code = blocks[0] if blocks else text
    if f"def {entry_point}" not in code:
        return prompt_stub + "\n" + code
    return code


def prose_words_outside_code(text: str) -> int:
    stripped = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    return len(stripped.split())


def verify_solution(code: str, test_code: str, entry_point: str) -> bool:
    script = f"{code}\n\n{test_code}\n\ncheck({entry_point})\n"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as tf:
        tf.write(script)
        tmp_path = tf.name
    try:
        res = subprocess.run(
            [sys.executable, tmp_path],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return res.returncode == 0
    except subprocess.TimeoutExpired:
        return False
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def eval_one(model: str, system_prompt: str | None, row: dict) -> dict:
    user_prompt = (
        "Complete the following Python function so it passes all edge cases. "
        "Provide the complete Python function in a ```python``` block.\n\n"
        f"{row['prompt']}"
    )
    try:
        resp = call_gemini(model, system_prompt, user_prompt)
        code = extract_python_code(resp["text"], row["prompt"], row["entry_point"])
        passed = verify_solution(code, row["test"], row["entry_point"])
        return {
            "task_id": row["task_id"],
            "passed": passed,
            "output_tokens": resp["output_tokens"],
            "thought_tokens": resp["thought_tokens"],
            "prose_words": prose_words_outside_code(resp["text"]),
            "elapsed_ms": resp["elapsed_ms"],
            "error": None,
        }
    except Exception as exc:
        return {
            "task_id": row["task_id"],
            "passed": False,
            "output_tokens": 0,
            "thought_tokens": 0,
            "prose_words": 0,
            "elapsed_ms": 0,
            "error": str(exc)[:120],
        }


def run_condition(model: str, label: str, system_prompt: str | None, rows: list[dict]) -> dict:
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        results = list(ex.map(lambda r: eval_one(model, system_prompt, r), rows))
    n = len(results)
    passed = sum(1 for r in results if r["passed"])
    errors = sum(1 for r in results if r["error"])
    avg_out_tok = round(sum(r["output_tokens"] for r in results) / n, 1)
    avg_thought_tok = round(sum(r["thought_tokens"] for r in results) / n, 1)
    avg_prose = round(sum(r["prose_words"] for r in results) / n, 1)
    avg_ms = round(sum(r["elapsed_ms"] for r in results) / n)
    print(f"[DONE] {model} | {label}: {passed}/{n} passed (errors={errors}, avg_out_tok={avg_out_tok})", flush=True)
    return {
        "model": model,
        "condition": label,
        "tasks": n,
        "passed": passed,
        "pass_at_1_pct": round((passed / n) * 100, 1),
        "api_errors": errors,
        "avg_output_tokens": avg_out_tok,
        "avg_thought_tokens": avg_thought_tok,
        "avg_prose_words_outside_code": avg_prose,
        "avg_latency_ms": avg_ms,
        "failed_tasks": [r["task_id"] for r in results if not r["passed"]],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["gemini-3.5-flash-lite", "gemini-4-hydrogen"])
    ap.add_argument("--offset", type=int, default=100)
    ap.add_argument("--length", type=int, default=20)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = fetch_humanevalplus(args.offset, args.length)
    ste_sys = load_ste_system_prompt()

    summary = []
    for model in args.models:
        summary.append(run_condition(model, "baseline", None, rows))
        summary.append(run_condition(model, "ste-command-v3", ste_sys, rows))

    out_path = OUT_DIR / f"humanevalplus_offset{args.offset}_n{args.length}.json"
    out_path.write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
