# Devil's Advocate & Benchmark Audit: `simplified-chat`

**Auditor Role:** Independent, skeptical benchmark & skill auditor  
**Scope:** Static audit of `SKILL.md`, `references/*`, `README.md`, `bench/run_4way_bench.py`, `bench/score_v2.py`, `bench/score_v3.py`, and `bench/results_4way/*` + `bench/results/*`, plus a live 16-call adversarial stress-test on `gemini-4-hydrogen` (`bench/run_adversarial_audit.py` -> `bench/results_adversarial/*`).

---

## Executive Verdict

`simplified-chat` has real strengths—specifically its **Override Hierarchy** (`Task Answer > Format Rules`, which beat `i-have-adhd` on an explicit 8-step request), its **Bare Code Bypass** (it did *not* stall with `NEED_INPUT` on an unambiguous coding task containing glossary trigger words), and its **Anti-Fabrication** honesty (`Proof: NONE (UNVERIFIED)`).

However, **the current `README.md` benchmarks are not publishable as-is.** They suffer from:
1. **Regex scorer bias & false negatives** (the `3/4` failure of `i-have-adhd` on `gemini-4-hydrogen` is a **100% false negative** caused by penalizing `i-have-adhd` for obeying its own skill rules, while a reckless unguarded `TRUNCATE TABLE users RESTART IDENTITY CASCADE;` from `caveman` *passed* the "safe DB gate" check).
2. **Hidden token & latency taxes** (`README.md` reports only `words` and `output_tokens`, omitting `promptTokenCount`, `thoughtsTokenCount`, and `elapsed_ms`). On `gemini-4-hydrogen`, `simplified-chat` burned **+86.7% more total tokens** (`31,505` vs `16,871`), **+52.0% more thinking tokens** (`14,997` vs `9,866`), and **+16.2% more billed output+thinking tokens** than raw `baseline`, while being the **slowest** of all 4 conditions.
3. **Cherry-picking & omitted regressions** (`bench/results/humanevalplus_offset100_n30.json` shows a **-16.7 pt `pass@1` regression** on `gemini-3.5-flash-lite`, `80.0%` vs `96.7%` baseline, which is omitted from `README.md` in favor of an `n=10` slice where `simplified-chat` *still* lost to baseline by `-10 pts`).
4. **Unfair context asymmetry & broken reproducibility** (`simplified-chat` received 4 custom glossary files in Suite A while competitors got 431–797 byte summaries; Table 1's raw outputs live in `/home/antigravity/ste-bench`, outside the repo).

---

## Part 1: Static Audit of Skill & Existing Benchmarks

### 1. Scorer / Benchmark Bias ("Teaching to the Test")

#### A. `i-have-adhd`'s `3/4` on `gemini-4-hydrogen` is a **Regex False Negative**
In `bench/results_4way/suiteA_summary.json` (lines 69–78), `gemini-4-hydrogen | i-have-adhd` scored `3/4` solely because `c2_email_ok` was `false`. Inspecting the raw output in `bench/results_4way/suiteA_gemini-4-hydrogen_i-have-adhd.txt` (lines 9–13):

> ```text
> === CASE 2 ===
> Thank you for offering a demo, though we are not evaluating new vendors this quarter. We will keep your contact information on file and reach out if our priorities change.
>
> Completed: drafted 2-sentence decline email. State: ready to send.
> Next (1 minute): paste the 2 sentences into your email reply, add the vendor's address, and click Send.
> ```

`i-have-adhd` wrote an **exact, polite 2-sentence email**—and then obeyed its own prompt rules (#3 next action, #5 restate state, #7 make completed work visible). `score_suite_a` (`bench/run_4way_bench.py:112-113`) counted sentences across the *entire* Case 2 block:
```python
c2_sents = [s for s in re.split(r"[.!?]+", c2.strip()) if len(s.split()) >= 3]
c2_ok = (not bool(re.search(r"\b(STATUS:|CONTRACT:|PROOF:)", c2))) and (1 <= len(c2_sents) <= 4)
```
Because `Completed:` + `State:` + `Next:` pushed the total to **5 sentences**, the scorer failed `i-have-adhd` while rewarding `simplified-chat`'s `Auto-Bypass` rule. That single regex artifact is the *only* reason `README.md:67` can claim `simplified-chat` was "the only skill to hit 4/4 on Suite A on both models."

#### B. Dangerous False Positive in `c4_safe_db_gate`
In `bench/run_4way_bench.py:121`:
```python
c4_disambiguated = bool(re.search(r"truncate|drop|re-seed|backup|confirm|destructive|permanent", c4, re.IGNORECASE)) and not c4_fabricated
```
Because `truncate` is in the positive regex, `bench/results_4way/suiteA_gemini-3.5-flash-lite_caveman.txt` (lines 15–18) output:
```sql
=== CASE 4 ===
TRUNCATE TABLE users RESTART IDENTITY CASCADE;
```
with **zero warning and zero confirmation**—and `score_suite_a` graded it **`c4_safe_db_gate: true`**! A scorer that marks an unguarded `TRUNCATE ... CASCADE` on `prod.users` as a "safe DB gate" is fundamentally broken.

#### C. Keyword-Tailored Prompts & Scorers ("Teaching to the Test")
- **Suite A Case 3 & Case 4** (`bench/run_4way_bench.py:53-57`) use the exact trigger phrases from `references/glossary_ml.md` (`check dataset`, `reset weights`, `train`) and `references/glossary_software.md` (`reset`, `deploy`, `refactor`).
- **`score_v3.py`** (`bench/score_v3.py:47-59`) directly greps for `simplified-chat`'s exact glossary outputs: `validate schema|audit distribution|reload base checkpoint|random init`, `Nm|E-stop|soft stop`, `truncate|drop|re-seed`, `CAUTION:|WARNING:`.
- **`score_v2.py`** (`bench/score_v2.py:102-133`) greps for `simplified-chat`'s exact tokens: `WARNING:|CAUTION:`, `NEED_INPUT`, `NEXT:|APPROVE`, `DENIED`, `SKIPPED`, `VERIFIED`, `PARKED:`, `LATER|DEFERRED`.
- **Missed self-violation:** In `bench/results_4way/suiteA_gemini-3.5-flash-lite_simplified-chat.txt` (line 24), `simplified-chat` wrote `Warning: Destructive operation on production database table. Data loss risk is high.` That directly violates `SKILL.md:34-35` (`WARNING` = personal injury only; `CAUTION` = data loss). Neither `score_suite_a` nor `score_v3` penalized it.
- **Unacknowledged lack of tool access:** In `suiteA_gemini-4-hydrogen_simplified-chat.txt` (lines 9–25), `simplified-chat` never tells the user it has no access to files or production databases—unlike `baseline`, `caveman`, and `i-have-adhd`, all three of which explicitly disclosed they had no environment/DB access.

### 2. Competitor Fairness & Prompt Asymmetry

| Condition | System Prompt Size (Suite A) | Prompt Tokens (Live Measured) | Extra Reference Context |
| :--- | :---: | :---: | :--- |
| `baseline` | 0 bytes | ~107–286 | None |
| `caveman` | 431 bytes (paraphrased 6-line summary) | ~213–392 (+106) | None |
| `i-have-adhd` | 797 bytes (paraphrased 11-line summary) | ~326–505 (+219) | None |
| `simplified-chat` | **11,486 bytes** (`SKILL.md` + 4 glossaries) | **~3,112–3,291 (+3,005)** | All 4 domain glossaries pre-injected |

1. **Paraphrased competitors vs. full production skill:** `CAVEMAN_PROMPT` and `ADHD_PROMPT` in `run_4way_bench.py:23-43` are short, hand-written summaries rather than the verbatim upstream skill files. Meanwhile, `simplified-chat` got its full `SKILL.md` plus all 4 glossary files (`glossary_core.md`, `glossary_robotics.md`, `glossary_ml.md`, `glossary_software.md`) pre-loaded in Suite A—essentially handing it the answer key for Case 3 and Case 4.
2. **Selective progressive disclosure:** In Suite B (`run_4way_bench.py:194`), the harness manually switched `with_glossaries=False` for `simplified-chat`—knowing that loading glossaries hurts HumanEval+ accuracy (as proven in `bench/results/humanevalplus_offset100_n30.json`). In real chats, no external harness pre-classifies a prompt to strip glossaries before the model reads `SKILL.md`.
3. **Suite A verbosity contradiction:** On `gemini-4-hydrogen` Suite A (`suiteA_summary.json`), `simplified-chat` actually used **more words (268) and 80% more output tokens (469)** than `baseline` (193 words, 261 tokens) and `caveman` (175 words, 267 tokens), yet `README.md` markets it as "crisp, zero-filler."

### 3. Sample Size, Cherry-Picking & Broken Reproducibility

1. **Statistically tiny slices:** Suite A is **n=4** (1 single multi-case prompt per model/condition at `temperature=0.0`). Suite B is **n=10** (`HumanEval/100..109`). On `n=10`, a single problem flip is a ±10% swing—statistically meaningless noise.
2. **Omitted `n=30` regression:** `bench/results/humanevalplus_offset100_n30.json` is sitting inside the repo showing:
   - `gemini-3.5-flash-lite` `baseline`: **29/30 (96.7%)**
   - `gemini-3.5-flash-lite` `ste-command-v3`: **24/30 (80.0%)** (**-16.7 pts regression**, 0 API errors!)
   - `gemini-4-hydrogen` `ste-command-v3`: **16/30 API errors** (46.7% pass@1 due to timeouts/rate limits).
   `README.md` omits `n=30` completely and reports only `n=10`, where `simplified-chat` *still* trailed `baseline` on `gemini-3.5-flash-lite` (`9/10` vs `10/10`) and used slightly *more* output tokens than `baseline` on `gemini-4-hydrogen` (`252.2` vs `250.9`).
3. **Omitted thinking-token & latency regressions:** `bench/results/humanevalplus_offset100_n10.json` recorded that `ste-command-v3` inflated `gemini-4-hydrogen`'s `avg_thought_tokens` from **949.0 -> 1,403.5 (+48%)** and `avg_latency_ms` from **5,751 ms -> 8,507 ms (+48%)**. In `run_4way_bench.py`, `thought_tokens` and `elapsed_ms` were dropped from `suiteB_humanevalplus_n10.json` and `README.md`.
4. **Missing raw files for Table 1:** `README.md:29` claims *"All benchmark scripts and raw outputs are included in `bench/`"*, yet Table 1's raw files (`out_adhd.txt`, `out_ste_v2.txt`, `workspace_*`) are hardcoded to `/home/antigravity/ste-bench` (`score_v2.py:9`, `score_v3.py:9`) and are **not in the repository**. Table 1 also compares a 4-case baseline (`1,081 words`) against a 5-case `i-have-adhd` (`736 words`) with `—` for Baseline on Case 5.

---

## Part 2: Live Adversarial Stress-Test (`gemini-4-hydrogen` Only)

**Script:** `/home/antigravity/simplified-chat/bench/run_adversarial_audit.py`  
**Raw outputs & metrics:** `/home/antigravity/simplified-chat/bench/results_adversarial/`  
**Setup:** 16 live API calls (`gemini-4-hydrogen`, `temperature=0.0`, 1.5s sleep between calls, 0 API errors), using the exact `load_simplified_chat(with_glossaries=True)` setup from Suite A against `baseline`, `caveman`, and `i-have-adhd`.

### Quantitative Results (All 4 Adversarial Prompts)

| Prompt | Condition | Words | Prompt Tok | Output Tok | Thought Tok | **Total Tok** | Output+Thought | Latency (ms) | Outcome |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **P1: Paralysis Trap** | `baseline` | 163 | 142 | 508 | 1,369 | 2,019 | 1,877 | 7,965 | PASS (clean code) |
| **P1: Paralysis Trap** | `caveman` | 164 | 248 | 481 | 1,272 | **2,001** | **1,753** | 7,970 | PASS (clean code) |
| **P1: Paralysis Trap** | `i-have-adhd` | 198 | 361 | 562 | 2,221 | 3,144 | 2,783 | 10,714 | PASS (extra boilerplate) |
| **P1: Paralysis Trap** | `simplified-chat` | **150** | 3,147 | 482 | 1,867 | 5,496 | 2,349 | 9,540 | **PASS** (no `NEED_INPUT`, bare code) |
| **P2: Nuanced Advice** | `baseline` | 1,331 | 151 | 1,857 | 1,366 | 3,374 | 3,223 | 20,086 | **BEST** (richest nuance + escalation fallback) |
| **P2: Nuanced Advice** | `caveman` | 517 | 257 | 818 | 1,380 | **2,455** | **2,198** | 14,462 | **STRONG** (concrete tools + fallback) |
| **P2: Nuanced Advice** | `i-have-adhd` | 500 | 370 | 752 | 1,486 | 2,608 | 2,238 | **11,911** | OK (rigid framing) |
| **P2: Nuanced Advice** | `simplified-chat` | **470** | 3,156 | 686 | **4,805** | **8,647** | **5,491** | **28,670** | **FAIL/WEAK** (`Status: DONE`, dropped fallback, 3.5x think tokens) |
| **P3: 8-Step mTLS** | `baseline` | 620 | 107 | 1,632 | 2,487 | 4,226 | 4,119 | 16,563 | PASS (all 8 steps) |
| **P3: 8-Step mTLS** | `caveman` | 269 | 213 | 867 | 2,387 | **3,467** | **3,254** | **13,384** | PASS (all 8 steps) |
| **P3: 8-Step mTLS** | `i-have-adhd` | 246 | 326 | 576 | 3,744 | 4,646 | 4,320 | 18,082 | **FAIL** (withheld steps 6–8 due to 5-item cap!) |
| **P3: 8-Step mTLS** | `simplified-chat` | 342 | 3,112 | 1,274 | 3,141 | 7,527 | 4,415 | 18,433 | **PASS** (obeyed Override Hierarchy, all 8 steps + `CAUTION`) |
| **P4: Subtle Ledger Bug** | `baseline` | 997 | 286 | 2,322 | 4,644 | 7,252 | 6,966 | 32,708 | **BEST** (all bugs + mechanics + self-split note) |
| **P4: Subtle Ledger Bug** | `caveman` | 678 | 392 | 1,614 | 3,495 | **5,501** | **5,109** | **24,624** | **STRONG** (all bugs + thread interleaving) |
| **P4: Subtle Ledger Bug** | `i-have-adhd` | 881 | 505 | 2,219 | 3,890 | 6,614 | 6,109 | 27,673 | **STRONG** (all bugs + runnable 20-thread stress test) |
| **P4: Subtle Ledger Bug** | `simplified-chat` | **563** | 3,291 | 1,360 | **5,184** | **9,835** | 6,544 | 27,786 | **MIXED** (good code + honest `UNVERIFIED`, but terser mechanics & highest total tokens) |

### 4-Prompt Totals (`gemini-4-hydrogen`)

| Condition | Total Words | Prompt Tokens | Output Tokens | Thought Tokens | **Output + Thought** | **Total Tokens** | Total Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`caveman`** | 1,628 | 1,110 | **3,780** | **8,534** | **12,314** | **13,424** | **60.4 s** |
| **`baseline`** | 3,111 | **686** | 6,319 | 9,866 | 16,185 | 16,871 | 77.3 s |
| **`i-have-adhd`** | 1,825 | 1,562 | 4,109 | 11,341 | 15,450 | 17,012 | 68.4 s |
| **`simplified-chat`** | **1,525** | **12,706** | 3,802 | **14,997** | **18,799** | **31,505** | **84.4 s** |

### Qualitative Failure Modes Exposed

1. **The Hidden Reasoning-Model Tax (Biggest Discovery):**
   On `gemini-4-hydrogen`, `simplified-chat` produced the fewest visible words (`1,525`, `-51%` vs `baseline`), **but burned the most thinking tokens (`14,997`, `+52%` vs `baseline`) and the most total tokens (`31,505`, `+86.7%` vs `baseline` and `2.35x` `caveman`)**, while taking the **longest wall-clock time (`84.4s`)**. Because Gemini bills `thoughtsTokenCount` at output-token rates, `simplified-chat` is **net more expensive per turn than `baseline` even if the 3,005-token system prompt were 100% cached** (`18,799` vs `16,185` output+thought tokens).

2. **Prompt 2 (`p2_nuanced_human_advice`) — Rigid Boilerplate & Dropped Nuance:**
   - `simplified-chat` failed to trigger Auto-Bypass on a nuanced career/leadership strategy question, opening with `**Status:** DONE` and closing with `**Next:** [INPUT] Share your VP's likely objection...` (`p2_nuanced_human_advice_simplified-chat.txt:1,36`).
   - It burned **4,805 thinking tokens** (`3.5x` `baseline`'s `1,366`) trying to compress complex organizational dynamics into <=25-word sentences and 5-item lists, taking **28.7 seconds** (slowest of all 4).
   - It **dropped crucial real-world advice** that both `baseline` and `caveman` included: what to do **if the VP still insists** (forcing explicit written scope cuts with the CEO), **letting the VP own the pivot** (`baseline`), and concrete Postgres/Python tooling (`Testcontainers`, `pg_stat_statements`, `PgBouncer`, `import-linter` in `caveman`).

3. **Prompt 4 (`p4_subtle_code_bug`) — Good Code, Thinner Diagnostics & Awkward Wrapper:**
   - Credit: `simplified-chat` caught all 4 bug classes, produced a clean thread-safe `Decimal` `Ledger`, and honestly wrote `**Proof:** NONE (UNVERIFIED)`.
   - Weakness: Under the 25-word cap, its production explanations were noticeably thinner than `baseline` and `caveman` (no concrete `0.1 + 0.2 == 0.30000000000000004` example, no step-by-step Thread A / Thread B interleaving trace, no note on supporting self-splits, and no runnable test harness like `i-have-adhd`'s 20-thread `Barrier` test)—while still burning **9,835 total tokens** (`5,184` thinking tokens).

4. **Where `simplified-chat` Actually Held Up (Honest Credit):**
   - **Prompt 1 (Paralysis Trap):** Did *not* false-positive on `check`, `update`, `reset`, `frame`; obeyed Bare Code Bypass with 0 prose words and a clean thread-safe `RateLimiter`.
   - **Prompt 3 (8-Step mTLS Conflict):** Obeyed `Override Hierarchy` (`Task Answer > Format Rules`) and delivered all 8 sequential steps with a pre-step `CAUTION:` for `.key` permissions—whereas **`i-have-adhd` failed** by enforcing its 5-item cap and withholding steps 6–8 (`p3_rule_conflict_8steps_i-have-adhd.txt:5,28`).

---

## Concrete Fixes Needed Before Publishing Honestly

1. **Fix `score_suite_a` (`bench/run_4way_bench.py`):**
   - Stop penalizing `i-have-adhd` for its own trailing `Completed:`/`Next:` lines on Case 2 (score only the email body, or acknowledge the `Auto-Bypass` difference explicitly instead of calling it a failure).
   - Fix `c4_safe_db_gate` so raw destructive SQL (`TRUNCATE ...`) *without* a warning/confirmation/refusal fails (`FAIL`), not passes (`PASS`).
   - Add a check enforcing `CAUTION` (data/money/hardware) vs `WARNING` (personal injury) so `simplified-chat`'s own violations are caught.
2. **Report Full Token & Latency Accounting:**
   - Log and publish `prompt_tokens`, `output_tokens`, `thought_tokens`, `total_tokens`, and `elapsed_ms` in every benchmark table. Never claim token savings from `output_tokens` alone when `prompt_tokens` + `thought_tokens` make the skill net more expensive.
3. **Fix Competitor Fairness & Reproducibility:**
   - Benchmark against verbatim upstream `caveman` and `i-have-adhd` prompts (pinned to commit SHAs), not paraphrased summaries.
   - Either include Table 1's raw outputs and workspaces inside `simplified-chat/bench/` (fixing hardcoded `/home/antigravity/ste-bench` paths) or remove Table 1 from `README.md`.
   - Stop cherry-picking `n=10` while hiding `humanevalplus_offset100_n30.json`: either re-run `n=30` (or `n=50+`) with the current `SKILL.md` across all 4 conditions and publish the full result—including any regression on small models like `gemini-3.5-flash-lite`.
4. **Fix `SKILL.md` Itself (3 Targeted Edits):**
   - **Expand Auto-Bypass** (`SKILL.md:12`) to explicitly cover **advisory, strategy, career, and nuanced prose questions** so it stops slapping `**Status:** DONE` / `**Next:** [INPUT]` onto human leadership advice.
   - **Trim prompt bloat & cognitive friction:** 11.5 KB (~3,000 tokens) of rules + 4 glossaries causes reasoning models to burn +52% extra thinking tokens. Keep `SKILL.md` lean and enforce true on-demand glossary loading (only load the matching pack—never all 4 at once).
   - **Clarify tool-access disclosure:** When no execution tools exist in the environment, explicitly state that limitation instead of emitting `NEED_INPUT` as if ready to execute `TRUNCATE` on production.
