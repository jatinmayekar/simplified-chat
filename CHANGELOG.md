# Changelog

## v4.2.0

### Core Skill & Protocols
- **Lean `SKILL.md` core:** ASD-STE100 short active sentences (steps <= 20 words, reports <= 25 words), formal `PRE / ACTION / INVARIANT / VERIFY` contracts, Auto-Bypass for casual/advisory/bare-code replies, Code Integrity safeguard, Anti-Fabrication rule, and 3-level Tufte / ANSI Z535 visual hierarchy.
- **Calm inline-code discipline:** Restricted backticks to runnable commands, code symbols, and file paths so dark-theme chat UIs stay free of noisy inline pill clutter.
- **On-demand protocols (`references/protocols.md`):** Added Section 6 **Patrol Comms** (Location-First + CAN Report: Conditions / Actions / Verified / Needs + closed-loop readback before risky actions) alongside `RECON`, `SPEC LOCK`, `STATE`, and `DISPATCH` / `REPORT`.
- **Pluggable glossaries:** Included `references/glossary_core.md`, `glossary_software.md`, `glossary_robotics.md`, and `glossary_ml.md`.

### Deterministic Verification Hook & CI
- **Multi-format trace verifier (`hooks/verify_contract.py`):** Zero-dependency verification supporting Claude Code JSONL (`tool_use` <-> `tool_result` + MCP + `stop_hook_active` loop guard), OpenAI / Codex (`function_call` <-> `function_call_output`), OpenTelemetry GenAI `execute_tool` spans, destructive-command caution gates, and grouped markdown glossary checks.
- **Example Claude Code config:** Added `hooks/claude-settings.example.json` using `--mode hook`.
- **Live BFCL v4 stress-test:** **0/48 false positives (0.0%)**, **128/128 adversarial lies caught (100.0% recall)**, 1.45 ms median latency.
- **Automated CI gate:** Added `.github/workflows/verify.yml` running `tests/test_verify_contract.py` and the unguarded-SQL smoke check on every push and pull request.

### Benchmarks (Committed in `bench/`)
- **LMArena Arena-Hard-Auto** (`lmarena-ai/arena-hard-auto-v0.1`, 7 clusters, held-out): **9.71 / 10 (#1 Overall)**, 450w (-41.4% vs. Baseline 768w).
- **AllenAI WildBench v2** (`allenai/WildBench`, offset 700, 6 categories, 2-pass neutral blind): **9.00 / 10 (#1 Skill)**, 632w (-29.2%, MAD 0.00); Baseline 9.67.
- **UC Berkeley BFCL v4** (`BFCL_v4_multi_turn_base`, 296 live tool calls): **4 / 4 (100% state)**, 97w (-12.6% vs. Baseline 111w).
- **Adversarial 4-Trap Stress-Test:** **40 / 40 (#1)**, **54.1 s (#1 fastest)**.
- **EvalPlus HumanEval+:** **10 / 10** on Gemini 4 Hydrogen (0 filler); **9 / 10** on Gemini 3.5 Flash-Lite (-37% output tokens).
- **Patrol-Comms v4.3 A/B check:** Kept core `SKILL.md` lean at v4.2 and Patrol Comms on-demand in `references/protocols.md`.

### Packaging & Documentation
- **Plugin manifests:** Added `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, and `plugin.json` with synced `skills/simplified-chat/` layout.
- **Publication-grade charts:** Added 300-DPI Dark and Light charts in `docs/images/` rendered with Lexend via `scripts/generate_paper_charts.py`.
- **README & reading comfort:** Deduplicated Benchmarks into one summary table, refreshed Methodology and Limitations, and added a compact Optional Display-Side Reading Comfort section (Lexend, Atkinson Hyperlegible Next, and open-source Bionic Reading links).
