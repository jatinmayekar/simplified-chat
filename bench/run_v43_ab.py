"""Run candidate v4.3 on the exact same 7 LMArena Arena-Hard-Auto clusters and
6 strictly held-out AllenAI WildBench v2 (offset=700) categories as v4.2, and
build randomized blind A/B bundles (v4.2 vs v4.3 vs Baseline) for fair judging.
"""

from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path("/home/antigravity/simplified-chat")
CAND_PATH = ROOT / "bench" / "SKILL_candidate_v4.3.md"
LM_DIR = ROOT / "bench" / "lmarena_4way"
WB_DIR = ROOT / "bench" / "wildbench_heldout_v42"
OUT_DIR = ROOT / "bench" / "v43_ab"
MODEL = "gemini-4-hydrogen"


def call_gemini(system_prompt: str, user_prompt: str) -> dict:
    api_key = os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={api_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.0},
    }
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
        "words": len(text.split()),
        "total_tokens": usage.get("totalTokenCount", 0),
        "thought_tokens": usage.get("thoughtsTokenCount", 0),
        "elapsed_ms": elapsed_ms,
    }


def main() -> None:
    (OUT_DIR / "lmarena_blind").mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "wildbench_blind").mkdir(parents=True, exist_ok=True)
    cand_prompt = CAND_PATH.read_text(encoding="utf-8")
    rng = random.Random(2026123143)

    # 1. LMArena Arena-Hard-Auto (7 clusters)
    lm_tasks = sorted((LM_DIR / "blind").glob("lm*_task.json"))
    lm_map = {}
    lm_metrics = []
    for tf in lm_tasks:
        task = json.loads(tf.read_text())
        tid = task["tid"]
        resp = call_gemini(cand_prompt, task["prompt"])
        (OUT_DIR / f"{tid}_v4.3.txt").write_text(resp["text"])
        v42_text = (LM_DIR / f"{tid}_simplified-chat-v4.2.txt").read_text()
        base_text = (LM_DIR / f"{tid}_baseline.txt").read_text()

        conds = [("baseline", base_text), ("v4.2", v42_text), ("v4.3", resp["text"])]
        rng.shuffle(conds)
        labels = ["Model_A", "Model_B", "Model_C"]
        lm_map[tid] = {l: c for l, (c, _) in zip(labels, conds)}
        (OUT_DIR / "lmarena_blind" / f"{tid}_task.json").write_text(tf.read_text())
        for l, (_, txt) in zip(labels, conds):
            (OUT_DIR / "lmarena_blind" / f"{tid}_{l}.txt").write_text(txt)
        lm_metrics.append({"tid": tid, "v4.3_words": resp["words"], "v4.2_words": len(v42_text.split()), "base_words": len(base_text.split()), "tok": resp["total_tokens"], "ms": resp["elapsed_ms"]})
        print(f"[LMArena {tid[:4]}] v4.3={resp['words']}w (v4.2={len(v42_text.split())}w, base={len(base_text.split())}w) tok={resp['total_tokens']}", flush=True)
        time.sleep(1.5)

    (OUT_DIR / "lmarena_blind" / "key_do_not_read_during_eval.json").write_text(json.dumps(lm_map, indent=2))

    # 2. Strictly Held-Out AllenAI WildBench v2 (offset=700, 6 categories)
    wb_tasks = sorted((WB_DIR / "blind_pass1").glob("ho*_task.json"))
    wb_map = {}
    wb_metrics = []
    for tf in wb_tasks:
        task = json.loads(tf.read_text())
        tid = task["tid"]
        resp = call_gemini(cand_prompt, task["prompt"])
        (OUT_DIR / f"{tid}_v4.3.txt").write_text(resp["text"])
        v42_text = (WB_DIR / f"{tid}_simplified-chat-v4.2.txt").read_text()
        base_text = (WB_DIR / f"{tid}_baseline.txt").read_text()

        conds = [("baseline", base_text), ("v4.2", v42_text), ("v4.3", resp["text"])]
        rng.shuffle(conds)
        labels = ["Model_A", "Model_B", "Model_C"]
        wb_map[tid] = {l: c for l, (c, _) in zip(labels, conds)}
        (OUT_DIR / "wildbench_blind" / f"{tid}_task.json").write_text(tf.read_text())
        for l, (_, txt) in zip(labels, conds):
            (OUT_DIR / "wildbench_blind" / f"{tid}_{l}.txt").write_text(txt)
        wb_metrics.append({"tid": tid, "v4.3_words": resp["words"], "v4.2_words": len(v42_text.split()), "base_words": len(base_text.split()), "tok": resp["total_tokens"], "ms": resp["elapsed_ms"]})
        print(f"[WildBench {tid[:4]}] v4.3={resp['words']}w (v4.2={len(v42_text.split())}w, base={len(base_text.split())}w) tok={resp['total_tokens']}", flush=True)
        time.sleep(1.5)

    (OUT_DIR / "wildbench_blind" / "key_do_not_read_during_eval.json").write_text(json.dumps(wb_map, indent=2))
    (OUT_DIR / "metrics.json").write_text(json.dumps({"lmarena": lm_metrics, "wildbench": wb_metrics}, indent=2))
    print("ALL 13 V4.3 CANDIDATE CALLS COMPLETE", flush=True)


if __name__ == "__main__":
    main()
