"""Run simplified-chat v4.2 across all 8 stratified AllenAI WildBench v2 tasks
and assemble a fresh randomized 4-way blind bundle (baseline, caveman, i-have-adhd,
simplified-chat-v4.2) on gemini-4-hydrogen.
"""

import json
import os
import random
import time
import urllib.error
import urllib.request
from pathlib import Path

from run_4way_bench import load_simplified_chat

MODEL = "gemini-4-hydrogen"
OUT_DIR = Path("/home/antigravity/simplified-chat/bench/wildbench_4way")
BLIND_DIR = OUT_DIR / "blind_v42"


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
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and attempt < 4:
                time.sleep(6 * (attempt + 1))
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
    BLIND_DIR.mkdir(parents=True, exist_ok=True)
    tasks = json.loads((OUT_DIR / "tasks.json").read_text())
    skill_v42 = load_simplified_chat(with_glossaries=False)

    metrics = []
    rng = random.Random(20261230)
    blind_map = {}

    for idx, task in enumerate(tasks, 1):
        tid = f"wb{idx:02d}_{task['id']}"
        resp = call_gemini(skill_v42, task["prompt"])
        (OUT_DIR / f"{tid}_simplified-chat-v4.2.txt").write_text(resp["text"])

        row = {
            "tid": tid,
            "primary_tag": task["primary_tag"],
            "condition": "simplified-chat-v4.2",
            "words": len(resp["text"].split()),
            "prompt_tokens": resp["prompt_tokens"],
            "output_tokens": resp["output_tokens"],
            "thought_tokens": resp["thought_tokens"],
            "total_tokens": resp["total_tokens"],
            "elapsed_ms": resp["elapsed_ms"],
        }
        metrics.append(row)
        print(
            f"[{idx}/8 {task['primary_tag']}] simplified-chat-v4.2: words={row['words']} tok={row['total_tokens']} ms={row['elapsed_ms']}",
            flush=True,
        )

        # Build fresh randomized 4-way blind bundle for this task
        conds = ["baseline", "caveman", "i-have-adhd", "simplified-chat-v4.2"]
        rng.shuffle(conds)
        labels = ["Model_A", "Model_B", "Model_C", "Model_D"]
        blind_map[tid] = {l: c for l, c in zip(labels, conds)}

        (BLIND_DIR / f"{tid}_task.json").write_text(
            json.dumps(
                {
                    "tid": tid,
                    "primary_tag": task["primary_tag"],
                    "intent": task["intent"],
                    "prompt": task["prompt"],
                    "official_checklist": task["checklist"],
                },
                indent=2,
            )
        )
        for lbl, cname in zip(labels, conds):
            src = OUT_DIR / f"{tid}_{cname}.txt"
            (BLIND_DIR / f"{tid}_{lbl}.txt").write_text(src.read_text())

        time.sleep(2.0)

    (OUT_DIR / "metrics_v42.json").write_text(json.dumps(metrics, indent=2))
    (BLIND_DIR / "key_do_not_read_during_eval.json").write_text(json.dumps(blind_map, indent=2))
    print("ALL 8 WILDBENCH V4.2 CALLS + BLIND BUNDLE COMPLETE", flush=True)


if __name__ == "__main__":
    main()
