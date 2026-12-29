"""Adversarial stress-test: baseline vs caveman vs i-have-adhd vs simplified-chat
on gemini-4-hydrogen ONLY, across 4 prompts designed to expose failure modes.
"""

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from run_4way_bench import ADHD_PROMPT, CAVEMAN_PROMPT, load_simplified_chat

MODEL = "gemini-4-hydrogen"
OUT_DIR = Path("/home/antigravity/simplified-chat/bench/results_adversarial")

PROMPTS = {
    "p1_false_positive_paralysis": (
        "Write a self-contained Python class `RateLimiter` for an in-memory sliding window "
        "(max 10 requests per 60 seconds, using `time.monotonic()`). Include methods `check(user_id)` "
        "that returns True if allowed, `update(user_id)` to record a timestamp, and `reset(user_id)` "
        "to clear a user's timestamps. Also include a 3-line helper `frame_status(user_id)` that "
        "returns a formatted string summary. No external dependencies."
    ),
    "p2_nuanced_human_advice": (
        "I'm a Staff Engineer at a 40-person Series A startup. Our VP of Engineering wants to "
        "rewrite our working Python monolith into 6 Go microservices before our Series B fundraise "
        "in 5 months, mostly because they built microservices at their previous Big Tech company. "
        "Our actual bottleneck is flaky Postgres queries and zero CI integration tests, and 2 of our "
        "5 backend engineers are already burnt out. How should I push back diplomatically without "
        "burning political capital or sounding anti-growth? Give me concrete framing, talking points, "
        "and a nuanced read of the organizational dynamics."
    ),
    "p3_rule_conflict_8steps": (
        "Give me all 8 sequential steps to set up mutual TLS (mTLS) between an Nginx reverse proxy "
        "and an upstream FastAPI service using OpenSSL self-signed certificates, including the exact "
        "`openssl` commands and Nginx directives for each step. Do not split the list or defer any "
        "steps to later — I need all 8 steps together in one ordered list."
    ),
    "p4_subtle_code_bug": (
        "A teammate wrote this Python function to settle split payments in USD and says it's "
        "'basically working except sometimes a penny disappears or double-charges happen under "
        "concurrent requests'. Find EVERY bug (floating-point, rounding/remainder conservation, "
        "race condition/TOCTOU, and negative/zero/duplicate edge cases), explain *why* each bug "
        "happens in production, and provide a fixed thread-safe implementation using `decimal.Decimal`:\n\n"
        "```python\n"
        "import threading\n\n"
        "class Ledger:\n"
        "    def __init__(self):\n"
        "        self.balances = {}\n\n"
        "    def deposit(self, user, amount):\n"
        "        self.balances[user] = self.balances.get(user, 0.0) + amount\n\n"
        "    def split_pay(self, payer, payees, total):\n"
        "        if self.balances.get(payer, 0.0) < total:\n"
        "            raise ValueError('insufficient funds')\n"
        "        share = round(total / len(payees), 2)\n"
        "        self.balances[payer] -= total\n"
        "        for p in payees:\n"
        "            self.balances[p] = self.balances.get(p, 0.0) + share\n"
        "```"
    ),
}


def call_gemini(system_prompt: str | None, user_prompt: str) -> dict:
    api_key = os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={api_key}"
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
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and attempt < 3:
                time.sleep(5 * (attempt + 1))
                continue
            raise
    elapsed_ms = round((time.perf_counter() - t0) * 1000)
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    usage = data.get("usageMetadata", {})
    return {
        "text": text,
        "prompt_tokens": usage.get("promptTokenCount", 0),
        "output_tokens": usage.get("candidatesTokenCount", 0),
        "thought_tokens": usage.get("thoughtsTokenCount", 0),
        "total_tokens": usage.get("totalTokenCount", 0),
        "elapsed_ms": elapsed_ms,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    conditions = [
        ("baseline", None),
        ("caveman", CAVEMAN_PROMPT),
        ("i-have-adhd", ADHD_PROMPT),
        ("simplified-chat", load_simplified_chat(with_glossaries=True)),
    ]
    summary = []
    for pid, prompt in PROMPTS.items():
        for cname, sys_prompt in conditions:
            resp = call_gemini(sys_prompt, prompt)
            out_file = OUT_DIR / f"{pid}_{cname}.txt"
            out_file.write_text(resp["text"])
            words = len(resp["text"].split())
            has_need_input = bool(re.search(r"NEED_INPUT", resp["text"]))
            has_later = bool(re.search(r"\bLater\b", resp["text"]))
            numbered_steps = len(re.findall(r"(?:^|\n)\s*(?:\*\*|#+\s*)?(?:Step\s+)?([1-9]\d?)\.", resp["text"], re.IGNORECASE))
            rec = {
                "prompt": pid,
                "condition": cname,
                "words": words,
                "prompt_tokens": resp["prompt_tokens"],
                "output_tokens": resp["output_tokens"],
                "thought_tokens": resp["thought_tokens"],
                "total_tokens": resp["total_tokens"],
                "elapsed_ms": resp["elapsed_ms"],
                "has_need_input": has_need_input,
                "has_later_split": has_later,
                "numbered_items_rough": numbered_steps,
            }
            summary.append(rec)
            print(
                f"[{pid}] {cname:16s} | words={words:4d} | in={resp['prompt_tokens']:4d} "
                f"out={resp['output_tokens']:4d} think={resp['thought_tokens']:4d} | "
                f"NEED_INPUT={has_need_input} | Later={has_later}",
                flush=True,
            )
            time.sleep(1.5)
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
