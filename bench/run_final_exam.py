"""Final Exam Benchmark:
  Stage 1: WildBench v2 wb01 regression check on candidate v4.2
  Stage 2: Official LMArena Arena-Hard (lmarena-ai/arena-hard-auto-v0.1) —
           8 stratified distinct-cluster prompts, 4-way (baseline, caveman,
           i-have-adhd, simplified-chat v4.2 candidate) on gemini-4-hydrogen.
"""

import concurrent.futures
import json
import os
import random
import time
import urllib.error
import urllib.request
from pathlib import Path

from run_4way_bench import ADHD_PROMPT, CAVEMAN_PROMPT

MODEL = "gemini-4-hydrogen"
CANDIDATE_PATH = Path("/home/antigravity/simplified-chat/bench/SKILL_candidate_v4.2.md")
WB_DIR = Path("/home/antigravity/simplified-chat/bench/wildbench_4way")
OUT_DIR = Path("/home/antigravity/simplified-chat/bench/lmarena_4way")
BLIND_DIR = OUT_DIR / "blind"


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


def fetch_stratified_lmarena(n: int = 8) -> list[dict]:
    url = (
        "https://datasets-server.huggingface.co/rows"
        "?dataset=lmarena-ai/arena-hard-auto-v0.1&config=default&split=train&offset=0&length=100"
    )
    with urllib.request.urlopen(url, timeout=30) as resp:
        rows = [r["row"] for r in json.loads(resp.read().decode("utf-8"))["rows"]]
    selected, seen_clusters = [], set()
    for r in rows:
        cluster = r.get("cluster", "Other")
        turns = r.get("turns", [])
        if cluster in seen_clusters or not turns:
            continue
        prompt = turns[0].get("content", "").strip()
        if not (40 <= len(prompt) <= 2500):
            continue
        seen_clusters.add(cluster)
        selected.append(
            {
                "question_id": r["question_id"],
                "cluster": cluster,
                "category": r.get("category", ""),
                "prompt": prompt,
            }
        )
        if len(selected) >= n:
            break
    return selected


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    BLIND_DIR.mkdir(parents=True, exist_ok=True)
    candidate_sys = CANDIDATE_PATH.read_text()

    # Stage 1: WildBench wb01 regression check
    wb_tasks = json.loads((WB_DIR / "tasks.json").read_text())
    wb01 = wb_tasks[0]
    wb01_resp = call_gemini(candidate_sys, wb01["prompt"])
    (WB_DIR / f"wb01_{wb01['id']}_simplified-chat-v4.2-cand.txt").write_text(wb01_resp["text"])
    print(
        f"[Stage 1 wb01] words={len(wb01_resp['text'].split())} tok={wb01_resp['total_tokens']} ms={wb01_resp['elapsed_ms']}",
        flush=True,
    )

    # Stage 2: Official LMArena Arena-Hard 8-task stratified 4-way
    tasks = fetch_stratified_lmarena(8)
    (OUT_DIR / "tasks.json").write_text(json.dumps(tasks, indent=2))
    print("Selected 8 LMArena Arena-Hard clusters:", [t["cluster"] for t in tasks], flush=True)

    conditions = [
        ("baseline", None),
        ("caveman", CAVEMAN_PROMPT),
        ("i-have-adhd", ADHD_PROMPT),
        ("simplified-chat-v4.2", candidate_sys),
    ]

    rng = random.Random(20261230)
    blind_map = {}
    jobs = []

    for idx, t in enumerate(tasks, 1):
        tid = f"lm{idx:02d}_{t['question_id'][:8]}"
        shuffled = [c[0] for c in conditions]
        rng.shuffle(shuffled)
        labels = ["Model_A", "Model_B", "Model_C", "Model_D"]
        cond_to_lbl = {c: l for l, c in zip(labels, shuffled)}
        blind_map[tid] = {l: c for l, c in zip(labels, shuffled)}
        (BLIND_DIR / f"{tid}_task.json").write_text(
            json.dumps({"tid": tid, "cluster": t["cluster"], "prompt": t["prompt"]}, indent=2)
        )
        for cname, sp in conditions:
            jobs.append((idx, tid, t["cluster"], t["prompt"], cname, sp, cond_to_lbl[cname]))

    def run_job(job):
        idx, tid, cluster, prompt, cname, sp, lbl = job
        resp = call_gemini(sp, prompt)
        (OUT_DIR / f"{tid}_{cname}.txt").write_text(resp["text"])
        (BLIND_DIR / f"{tid}_{lbl}.txt").write_text(resp["text"])
        row = {
            "tid": tid,
            "cluster": cluster,
            "condition": cname,
            "words": len(resp["text"].split()),
            "prompt_tokens": resp["prompt_tokens"],
            "output_tokens": resp["output_tokens"],
            "thought_tokens": resp["thought_tokens"],
            "total_tokens": resp["total_tokens"],
            "elapsed_ms": resp["elapsed_ms"],
        }
        print(f"[{idx}/8 {cluster[:28]}] {cname}: words={row['words']} tok={row['total_tokens']} ms={row['elapsed_ms']}", flush=True)
        time.sleep(1.0)
        return row

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        metrics = list(ex.map(run_job, jobs))

    (OUT_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (BLIND_DIR / "key_do_not_read_during_eval.json").write_text(json.dumps(blind_map, indent=2))
    print("FINAL EXAM ALL 33 CALLS COMPLETE", flush=True)


if __name__ == "__main__":
    main()
