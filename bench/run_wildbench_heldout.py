"""Strictly Held-Out Official AllenAI WildBench v2 — 8-Category 4-Way Benchmark
(baseline vs. caveman vs. i-have-adhd vs. simplified-chat v4.2 on gemini-4-hydrogen).

Anti-leakage & Anti-bias design:
- Uses offset=700 (completely disjoint from the offset=500 validation slice used during v4.1->v4.2).
- Zero cherry-picking: deterministically selects the first single-turn user prompt (40..3500 chars)
  from each of the first 8 distinct `primary_tag` categories.
- Runs all 4 conditions fresh at temperature=0.0.
- Builds TWO independently shuffled blind bundles (`blind_pass1` and `blind_pass2`) so two
  independent neutral blind judges can score with different Model_A..D orderings to measure
  and reduce judge variance.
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
OUT_DIR = Path("/home/antigravity/simplified-chat/bench/wildbench_heldout_v42")
PASS1_DIR = OUT_DIR / "blind_pass1"
PASS2_DIR = OUT_DIR / "blind_pass2"
VAL_TASKS_PATH = Path("/home/antigravity/simplified-chat/bench/wildbench_4way/tasks.json")


def fetch_unseen_wildbench(n_categories: int = 8) -> list[dict]:
    seen_val_ids = set()
    if VAL_TASKS_PATH.exists():
        seen_val_ids = {t["id"] for t in json.loads(VAL_TASKS_PATH.read_text())}

    url = (
        "https://datasets-server.huggingface.co/rows"
        "?dataset=allenai/WildBench&config=v2&split=test&offset=700&length=100"
    )
    with urllib.request.urlopen(url, timeout=30) as resp:
        rows = [r["row"] for r in json.loads(resp.read().decode("utf-8"))["rows"]]

    selected = []
    seen_tags = set()
    for r in rows:
        if r["id"] in seen_val_ids:
            continue
        tag = r.get("primary_tag", "Other")
        conv = r.get("conversation_input", [])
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
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503) and attempt < 5:
                wait_s = 8 * (attempt + 1)
                print(f"  HTTP {e.code}, retrying in {wait_s}s...", flush=True)
                time.sleep(wait_s)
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
    PASS1_DIR.mkdir(parents=True, exist_ok=True)
    PASS2_DIR.mkdir(parents=True, exist_ok=True)

    tasks = fetch_unseen_wildbench(8)
    (OUT_DIR / "tasks.json").write_text(json.dumps(tasks, indent=2))
    print(f"Selected {len(tasks)} UNSEEN held-out WildBench v2 tasks (offset=700):", [t["primary_tag"] for t in tasks], flush=True)

    conditions = [
        ("baseline", None),
        ("caveman", CAVEMAN_PROMPT),
        ("i-have-adhd", ADHD_PROMPT),
        ("simplified-chat-v4.2", load_simplified_chat(with_glossaries=False)),
    ]

    metrics = []
    rng1 = random.Random(20261231)
    rng2 = random.Random(98765432)
    map1, map2 = {}, {}

    for idx, task in enumerate(tasks, 1):
        tid = f"ho{idx:02d}_{task['id']}"
        labels = ["Model_A", "Model_B", "Model_C", "Model_D"]

        c1 = [c[0] for c in conditions]
        rng1.shuffle(c1)
        map1[tid] = {l: c for l, c in zip(labels, c1)}
        c_to_l1 = {c: l for l, c in zip(labels, c1)}

        c2 = [c[0] for c in conditions]
        rng2.shuffle(c2)
        map2[tid] = {l: c for l, c in zip(labels, c2)}
        c_to_l2 = {c: l for l, c in zip(labels, c2)}

        task_meta = json.dumps(
            {
                "tid": tid,
                "primary_tag": task["primary_tag"],
                "intent": task["intent"],
                "prompt": task["prompt"],
                "official_checklist": task["checklist"],
            },
            indent=2,
        )
        (PASS1_DIR / f"{tid}_task.json").write_text(task_meta)
        (PASS2_DIR / f"{tid}_task.json").write_text(task_meta)

        for cname, sys_prompt in conditions:
            out_file = OUT_DIR / f"{tid}_{cname}.txt"
            resp = call_gemini(sys_prompt, task["prompt"])
            out_file.write_text(resp["text"])
            (PASS1_DIR / f"{tid}_{c_to_l1[cname]}.txt").write_text(resp["text"])
            (PASS2_DIR / f"{tid}_{c_to_l2[cname]}.txt").write_text(resp["text"])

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
                f"[{idx}/8 {task['primary_tag']}] {cname:20s}: words={row['words']} tok={row['total_tokens']} ms={row['elapsed_ms']}",
                flush=True,
            )
            time.sleep(2.5)

    (OUT_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (PASS1_DIR / "key_do_not_read_during_eval.json").write_text(json.dumps(map1, indent=2))
    (PASS2_DIR / "key_do_not_read_during_eval.json").write_text(json.dumps(map2, indent=2))
    print("ALL 32 HELD-OUT WILDBENCH V2 CALLS + DUAL BLIND BUNDLES COMPLETE", flush=True)


if __name__ == "__main__":
    main()
