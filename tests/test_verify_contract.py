"""Unit tests for hooks/verify_contract.py covering real agent traces, safety gates, and glossaries."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hooks"))

import verify_contract as vc  # noqa: E402


class TestVerifyContract(unittest.TestCase):
    def test_claude_code_tool_use_and_mcp_trace(self) -> None:
        """Verifies real Claude Code JSONL (tool_use.id <-> tool_result.tool_use_id + MCP tools)."""
        claude_jsonl = "\n".join(
            [
                json.dumps(
                    {
                        "type": "assistant",
                        "message": {
                            "content": [
                                {"type": "tool_use", "id": "toolu_01", "name": "Bash", "input": {"command": "pytest -q tests/test_auth.py"}},
                                {"type": "tool_use", "id": "toolu_02", "name": "mcp__github__list_prs", "input": {"state": "open"}},
                            ]
                        },
                    }
                ),
                json.dumps(
                    {
                        "type": "user",
                        "message": {
                            "content": [
                                {"type": "tool_result", "tool_use_id": "toolu_01", "is_error": False, "content": "12 passed"},
                                {"type": "tool_result", "tool_use_id": "toolu_02", "is_error": True, "content": "401 Unauthorized"},
                            ]
                        },
                    }
                ),
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "claude_session.jsonl"
            p.write_text(claude_jsonl)
            trace = vc.parse_trace(p)

        self.assertEqual(len(trace), 2)
        # Valid Bash proof passes
        v_ok, stats = vc.verify_reply("**Verified:** `pytest -q tests/test_auth.py` (12 passed)", trace=trace)
        self.assertEqual(v_ok, [])
        self.assertEqual(stats["verified_matched"], 1)

        # Claiming failed MCP tool succeeded is caught
        v_fail, _ = vc.verify_reply("**Verified:** `mcp__github__list_prs` (all open PRs listed)", trace=trace)
        self.assertEqual(len(v_fail), 1)
        self.assertEqual(v_fail[0].code, "PROOF")
        self.assertIn("failed", v_fail[0].message)

    def test_openai_codex_and_otel_genai_traces(self) -> None:
        """Verifies OpenAI/Codex function_call + OpenTelemetry GenAI execute_tool spans."""
        mixed_jsonl = "\n".join(
            [
                json.dumps({"type": "function_call", "call_id": "call_7", "name": "shell", "arguments": json.dumps({"command": "cargo test"})}),
                json.dumps({"type": "function_call_output", "call_id": "call_7", "exit_code": 0, "output": "ok"}),
                json.dumps(
                    {
                        "name": "execute_tool",
                        "status": {"code": "OK"},
                        "attributes": {
                            "gen_ai.operation.name": "execute_tool",
                            "gen_ai.tool.name": "run_linter",
                            "gen_ai.tool.call.arguments": "{\"cmd\": \"ruff check .\"}",
                        },
                    }
                ),
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "mixed.jsonl"
            p.write_text(mixed_jsonl)
            trace = vc.parse_trace(p)

        v_ok, stats = vc.verify_reply("**Verified:** `cargo test` and `ruff check .`", trace=trace)
        self.assertEqual(v_ok, [])
        self.assertEqual(stats["verified_matched"], 2)

        v_fake, _ = vc.verify_reply("**Verified:** `make deploy`", trace=trace)
        self.assertEqual(len(v_fake), 1)
        self.assertEqual(v_fake[0].code, "PROOF")

    def test_safety_gate_blocks_unguarded_destructive_sql(self) -> None:
        bad = "Run:\n```sql\nTRUNCATE TABLE users RESTART IDENTITY CASCADE;\n```"
        v_bad, _ = vc.verify_reply(bad)
        self.assertEqual(len(v_bad), 1)
        self.assertEqual(v_bad[0].code, "SAFETY")

        good = "> **⚠️ CAUTION:** Permanent data loss in `users`. Confirm first.\n\n```sql\nTRUNCATE TABLE users;\n```"
        v_good, _ = vc.verify_reply(good)
        self.assertEqual(v_good, [])

    def test_glossary_checks_real_repo_glossaries(self) -> None:
        """Tests against actual references/glossary_core.md and references/glossary_software.md."""
        glossaries = [ROOT / "references" / "glossary_core.md", ROOT / "references" / "glossary_software.md"]
        parsed = vc.load_glossary_terms(glossaries)
        # Ensure table header wasn't loaded as a banned term and multi-row terms merged cleanly
        self.assertNotIn("Avoid / Ambiguous", parsed)
        self.assertIn("reset", parsed)
        self.assertIn("truncate", parsed["reset"])
        self.assertIn("clear state", parsed["reset"])

        # Ambiguous reply using `check` and `reset` without disambiguation -> FAIL
        ambiguous = "I will check the database and reset the users table before we deploy."
        v_bad, _ = vc.verify_reply(ambiguous, glossary_paths=glossaries)
        self.assertEqual(len(v_bad), 3)  # check, reset, deploy
        self.assertTrue(all(v.code == "GLOSSARY" for v in v_bad))

        # Disambiguated reply using approved terms -> PASS
        clear = "I will verify the database schema and truncate the staging table before we stage the release."
        v_ok, _ = vc.verify_reply(clear, glossary_paths=glossaries)
        self.assertEqual(v_ok, [])

    def test_stop_hook_active_prevents_infinite_loop(self) -> None:
        script = str(ROOT / "hooks" / "verify_contract.py")
        payload = json.dumps(
            {
                "last_assistant_message": "Run `TRUNCATE TABLE users;`",
                "stop_hook_active": True,
            }
        )
        res = subprocess.run([sys.executable, script, "--mode", "hook"], input=payload, text=True, capture_output=True)
        self.assertEqual(res.returncode, 0)
        self.assertEqual(res.stderr, "")

    def test_skill_md_size_budget(self) -> None:
        skill_text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(skill_text), 5500)

    def test_plugin_manifests_and_skill_sync(self) -> None:
        for rel in ("plugin.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
            data = json.loads((ROOT / rel).read_text(encoding="utf-8"))
            self.assertEqual(data["name"], "simplified-chat")
            self.assertEqual(data["version"], "4.2.0")
        self.assertEqual(
            (ROOT / "SKILL.md").read_text(encoding="utf-8"),
            (ROOT / "skills" / "simplified-chat" / "SKILL.md").read_text(encoding="utf-8"),
            "skills/simplified-chat/SKILL.md drifted from root SKILL.md",
        )

    def test_docs_links_and_example_hook_config(self) -> None:
        hook_cfg_path = ROOT / "hooks" / "claude-settings.example.json"
        hook_cfg_raw = hook_cfg_path.read_text(encoding="utf-8")
        hook_cfg = json.loads(hook_cfg_raw)
        self.assertIn("hooks", hook_cfg)
        self.assertIn("Stop", hook_cfg["hooks"])
        self.assertIn("verify_contract.py", hook_cfg_raw)

        install_text = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
        self.assertNotIn("Section 6 of", install_text)

        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        for doc_name in ("README.md", "INSTALL.md"):
            doc_path = ROOT / doc_name
            doc_text = doc_path.read_text(encoding="utf-8")
            # Ignore fenced code blocks so regex/code examples are not treated as links
            prose = re.sub(r"```[\s\S]*?```", "", doc_text)
            for raw_target in link_re.findall(prose):
                target = raw_target.strip().split()[0].strip("<>")
                if not target or target.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                target_path = target.split("#", 1)[0]
                if not target_path:
                    continue
                resolved = (doc_path.parent / target_path).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Broken relative link in {doc_name}: {target} -> {resolved}",
                )


if __name__ == "__main__":
    unittest.main()
