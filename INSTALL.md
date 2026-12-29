# Installing `simplified-chat`

`simplified-chat` follows the open `SKILL.md` Agent Skills standard and works across any AI coding harness or chat platform.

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

## Adding Your Own Domain Glossary Pack
Create `references/glossary_<domain>.md` (e.g., `glossary_finance.md`, `glossary_ops.md`, `glossary_embedded.md`) with a `Banned / Ambiguous -> Approved Term -> Locked Meaning` table and add a 1-line trigger under Section 6 of `SKILL.md`.
