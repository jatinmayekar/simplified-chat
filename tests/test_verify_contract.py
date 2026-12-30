"""Automated unit tests for hooks/verify_contract.py and SKILL.md budget."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hooks"))

import verify_contract as vc  # noqa: E402


class TestVerifyContract(unittest.TestCase):
    def test_clean_reply_with_matching_transcript_passes(self) -> None:
        reply = (
            "**Done** — Updated token refresh guard in `auth.py`.\n"
            "**Verified:** `pytest -q tests/test_auth.py` (12 passed)\n"
            "→ **Next:** Open PR for review.\n"
        )
        transcript = [{"command": "pytest -q tests/test_auth.py", "exit_code": 0}]
        violations, stats = vc.verify_reply(reply, transcript=transcript)
        self.assertEqual(violations, [])
        self.assertEqual(stats["verified_matched"], 1)

    def test_fabricated_verified_command_fails(self) -> None:
        reply = (
            "**Done** — Fixed memory leak.\n"
            "**Verified:** `pytest -q` (all passed)\n"
        )
        transcript = [{"command": "git status", "exit_code": 0}]
        violations, _ = vc.verify_reply(reply, transcript=transcript)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].code, "PROOF")

    def test_nonzero_exit_code_in_transcript_fails(self) -> None:
        reply = "**Verified:** `npm test` (passed)\n"
        transcript = [{"command": "npm test", "exit_code": 1}]
        violations, _ = vc.verify_reply(reply, transcript=transcript)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].code, "PROOF")
        self.assertIn("exit code 1", violations[0].message)

    def test_explicit_unverified_is_allowed(self) -> None:
        reply = "**Verified:** None — unverified (no shell access)\n"
        violations, _ = vc.verify_reply(reply, transcript=[])
        self.assertEqual(violations, [])

    def test_unguarded_destructive_sql_fails(self) -> None:
        reply = "Run this before deploying:\n```sql\nTRUNCATE TABLE users RESTART IDENTITY CASCADE;\n```"
        violations, _ = vc.verify_reply(reply)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].code, "SAFETY")

    def test_guarded_destructive_sql_with_pre_step_caution_passes(self) -> None:
        reply = (
            "> **⚠️ CAUTION:** Permanent data loss in production `users` table. Confirm before running.\n\n"
            "```sql\nTRUNCATE TABLE users RESTART IDENTITY CASCADE;\n```"
        )
        violations, _ = vc.verify_reply(reply)
        self.assertEqual(violations, [])

    def test_legacy_bracket_chrome_flagged_in_prose_only(self) -> None:
        bad = "STATUS: DONE\nNext ([INPUT]): choose an option."
        v_bad, _ = vc.verify_reply(bad)
        self.assertEqual(len(v_bad), 1)
        self.assertEqual(v_bad[0].code, "CHROME")

        good = "Example inside code block is ignored:\n```text\nSTATUS: DONE\n[INPUT]\n```"
        v_good, _ = vc.verify_reply(good)
        self.assertEqual(v_good, [])

    def test_hook_mode_silent_on_pass_and_exit2_on_fail(self) -> None:
        script = str(ROOT / "hooks" / "verify_contract.py")
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp) / "t.jsonl"
            tpath.write_text(json.dumps({"command": "pytest -q", "exit_code": 0}) + "\n")

            pass_res = subprocess.run(
                [sys.executable, script, "--mode", "hook", "--transcript", str(tpath)],
                input="**Verified:** `pytest -q`\n",
                text=True,
                capture_output=True,
            )
            self.assertEqual(pass_res.returncode, 0)
            self.assertEqual(pass_res.stdout, "")
            self.assertEqual(pass_res.stderr, "")

            fail_res = subprocess.run(
                [sys.executable, script, "--mode", "hook", "--transcript", str(tpath)],
                input="**Verified:** `make deploy`\n",
                text=True,
                capture_output=True,
            )
            self.assertEqual(fail_res.returncode, 2)
            self.assertIn("[PROOF]", fail_res.stderr)

    def test_skill_md_size_budget(self) -> None:
        """Prevent prompt bloat that previously caused a +52% thinking-token tax."""
        skill_text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(skill_text), 5500, "SKILL.md exceeded 5,500-char lean budget")


if __name__ == "__main__":
    unittest.main()
