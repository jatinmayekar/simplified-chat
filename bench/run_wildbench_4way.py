"""Official AllenAI WildBench v2 — 8-Task Stratified 4-Way Benchmark
(baseline vs. caveman vs. i-have-adhd vs. simplified-chat v4.1 on gemini-4-hydrogen).

Zero cherry-picking: deterministically selects the first single-turn task from each
of the first 8 distinct `primary_tag` categories in `allenai/WildBench` (v2, test).
Creates a randomized blind Model_A..D bundle paired with AllenAI's official per-task
checklists for unbiased LLM-as-a-Judge scoring.
"""

import json
import os
import random
import time
import urllib.error
import urllib.request
from pathlib import Path

from run_4way_bench import ADHD_PROMPT, CAVEMAN_PROMPT, load_simplified_chat

MODEL = "gemini-4-hydrogen"
OUT_DIR = Path("/home/antigravity/simplified-chat/bench/wildbench_4way")
BLIND_DIR = OUT_DIR / "blind"


def fetch_stratified_wildbench(n_categories: int = 8) -> list[dict]:
    url = (
        "https://datasets-server.huggingface.co/rows"
        "?dataset=allenai/WildBench&config=v2&split=test&offset=500&length=100"
    )
    with urllib.request.urlopen(url, timeout=30) as resp:
        rows = [r["row"] for r in json.loads(resp.read().decode("utf-8"))["rows"]]

    selected = []
    seen_tags = set()
    for r in rows:
        tag = r.get("primary_tag", "Other")
        conv = r.get("conversation_input", [])
        # Pick clean single-turn user prompts (len == 1, <= 3500 chars) across distinct categories
        if tag in seen_tags or len(conv) != 1 or conv[0].get("role") != "user":
            continue
        prompt_text = conv[0].get("content", "").strip()
        if not (40 <= len(prompt_text) <= 3500):
            continue
        seen_tags.add(tag)
        selected.append(
            {
                "id": r["id"],
                "primary_tag": tag,
                "intent": r.get("intent", ""),
                "prompt": prompt_text,
                "checklist": r.get("checklist", []),
            }
        )
        if len(selected) >= n_categories:
            break
    return selected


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
    BLIND_DIR.mkdir(parents=True, exist_ok=True)

    tasks = fetch_stratified_wildbench(8)
    (OUT_DIR / "tasks.json").write_text(json.dumps(tasks, indent=2))
    print(f"Selected {len(tasks)} stratified WildBench v2 tasks:", [t["primary_tag"] for t in tasks], flush=True)

    conditions = [
        ("baseline", None),
        ("caveman", CAVEMAN_PROMPT),
        ("i-have-adhd", ADHD_PROMPT),
        ("simplified-chat", load_simplified_chat(with_glossaries=False)),
    ]

    metrics = []
    rng = random.Random(20261229)
    blind_map = {}

    for idx, task in enumerate(tasks, 1):
        tid = f"wb{idx:02d}_{task['id']}"
        shuffled_conds = [c[0] for c in conditions]
        rng.shuffle(shuffled_conds)
        labels = ["Model_A", "Model_B", "Model_C", "Model_D"]
        cond_to_lbl = {c: l for l, c in zip(labels, shuffled_conds)}
        blind_map[tid] = {l: c for l, c in zip(labels, shuffled_conds)}

        # Save task prompt + official checklist for blind judge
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

        for cname, sys_prompt in conditions:
            resp = call_gemini(sys_prompt, task["prompt"])
            (OUT_DIR / f"{tid}_{cname}.txt").write_text(resp["text"])
            (BLIND_DIR / f"{tid}_{cond_to_lbl[cname]}.txt").write_text(resp["text"])
            row = {
                "tid": tid,
                "primary_tag": task["primary_tag"],
                "condition": cname,
                "words": len(resp["text"].split()),
                "prompt_tokens": resp["prompt_tokens"],
                "output_tokens": resp["output_tokens"],
                "thought_tokens": resp["thought_tokens"],
                "total_tokens": resp["total_tokens"],
                "elapsed_ms": resp["elapsed_ms"],
            }
            metrics.append(row)
            print(
                f"[{idx}/8 {task['primary_tag']}] {cname}: words={row['words']} tok={row['total_tokens']} ms={row['elapsed_ms']}",
                flush=True,
            )
            time.sleep(1.5)

    (OUT_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (BLIND_DIR / "key_do_not_read_during_eval.json").write_text(json.dumps(blind_map, indent=2))
    print("ALL 32 WILDBENCH CALLS COMPLETE", flush=True)


if __name__ == "__main__":
    main()
