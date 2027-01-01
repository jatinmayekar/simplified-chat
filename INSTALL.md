# Installing `simplified-chat`

`simplified-chat` follows the open `SKILL.md` Agent Skills standard and works across any AI coding harness or chat platform.

## Lite Version (Zero Install — Any Bare Model)

Paste this 10-line block into ChatGPT Custom Instructions, Claude Preferences, Gemini Gems, Cursor Rules, or `CLAUDE.md` (~150 tokens):

```text
Match response shape to the task.
1. Casual chat, emails, strategy, or pure no-tool Q&A -> reply naturally
   with zero filler or preamble.
2. Code brevity applies to prose only -> never drop masks, locks,
   validation, or edge-case guards.
3. Never fabricate file edits, commands, or test results; if unverified,
   say "Verified: None — unverified".
4. Put warnings/cautions BEFORE any risky or destructive step
   (> **⚠️ CAUTION:** ...); halt and disambiguate destructive requests.
5. For concrete tasks with files/tools, report only: **Done** (1 line),
   **Verified:** `<exact command + result>`, and `→ **Next:**` (1 action).
6. Use short active sentences (<= 20 words for steps), keep domain terms
   exact (no loose synonyms), and avoid bracket chrome (`[INPUT]`, `STATUS:`).
7. Override hierarchy: Safety > Explicit User Request > Format Rules.
```

## Antigravity

Copy `simplified-chat/` into your project's `.agents/skills/simplified-chat/` or global `~/.gemini/config/skills/simplified-chat/` directory.

## Claude Code

```bash
git clone https://github.com/jatinmayekar/simplified-chat ~/.claude/skills/simplified-chat
```

Invoke with `/simplified-chat` or reference it in `CLAUDE.md`.

## Codex CLI

```bash
git clone https://github.com/jatinmayekar/simplified-chat ~/.agents/skills/simplified-chat
```

Invoke with `$simplified-chat`.

## Cursor / Windsurf / OpenCode

Copy `simplified-chat/` into `.cursor/skills/simplified-chat/` (or `.agents/skills/simplified-chat/`), or paste `SKILL.md` into `.cursorrules` / `AGENTS.md`.

## Hermes Agent

```bash
hermes skills install jatinmayekar/simplified-chat
```

## Any Chat UI / API / Local Model (Qwen, Ollama, Gemini, ChatGPT)

Paste `SKILL.md` (plus `references/glossary_core.md` and any matching domain pack) into your System Prompt, Custom Instructions, or Gem.

## Plugin Packaging

This repository ships synced manifests for multi-platform plugin installation:

- **Claude Plugin:** [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json)
- **ChatGPT / Codex Plugin:** [`.codex-plugin/plugin.json`](.codex-plugin/plugin.json) (points at `skills/`)
- **Agent Plugins 1.0:** [`plugin.json`](plugin.json)

The packaged skill copy at `skills/simplified-chat/` stays synced with root `SKILL.md` and `references/protocols.md` (checked by CI).

## Deterministic Verification Hook (`hooks/verify_contract.py`)

`hooks/verify_contract.py` is a zero-dependency local verifier that checks replies against real tool-execution traces (Claude Code `tool_use`/`tool_result` + MCP, OpenAI/Codex `function_call`, OpenTelemetry GenAI `execute_tool` spans), destructive-command caution gates, and optional domain glossaries.

### Claude Code `Stop` Hook

Copy the snippet from [`hooks/claude-settings.example.json`](hooks/claude-settings.example.json) into `~/.claude/settings.json` (or `.claude/settings.json`) and replace `/path/to/simplified-chat` with your clone path:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 /path/to/simplified-chat/hooks/verify_contract.py --mode hook"
          }
        ]
      }
    ]
  }
}
```

In `--mode hook`, the script reads `transcript_path`, `last_assistant_message`, and `stop_hook_active` from stdin, stays silent on PASS (exit 0), and exits 2 with stderr feedback on FAIL so the agent corrects its reply before finishing. It honors `stop_hook_active` to prevent retry loops.

### CLI Usage (Codex, OpenTelemetry, CI, and Glossaries)

```bash
python3 hooks/verify_contract.py \
  --reply reply.md \
  --trace session.jsonl \
  --glossary references/glossary_core.md \
  --glossary references/glossary_software.md
```

Pass `--json` for machine-readable output. `--transcript` is accepted as an alias for `--trace`.

## On-Demand Protocols (`references/protocols.md`)

Keep core `SKILL.md` lean and load [`references/protocols.md`](references/protocols.md) only when needed:

- **Large Repo (`RECON`) & Greenfield (`SPEC LOCK`):** Bounded file reconnaissance and milestone specs before high-blast-radius edits.
- **Long-Chat Checkpoints (`STATE`):** Compact anchored state tracking across long sessions and fresh-agent handoffs.
- **Multi-Agent Orchestration (`DISPATCH` / `REPORT`):** Typed coordinator-worker packets with proof requirements.
- **Patrol Comms (Section 6):** Location-First + CAN Report (Conditions / Actions / Verified / Needs) and closed-loop readback before risky actions.

## Adding Your Own Domain Glossary Pack

Create `references/glossary_<domain>.md` (e.g., `glossary_finance.md`, `glossary_ops.md`, `glossary_embedded.md`) with an `Avoid / Ambiguous | Approved Term(s) | Locked Meaning` table and add a 1-line trigger under Section 4 of `SKILL.md`.
