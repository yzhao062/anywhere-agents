"""Check prun's executor table, invocation examples and dispatcher links."""
from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "prun" / "SKILL.md"
POINTER = ROOT / ".claude" / "commands" / "prun.md"
OPENAI = ROOT / "skills" / "prun" / "agents" / "openai.yaml"


def executors_table(text: str) -> list[list[str]]:
    """Rows of the table under the Executors heading, header and rule excluded."""
    section = text.split("\n## Executors\n", 1)[1].split("\n## ", 1)[0]
    rows = []
    for line in section.splitlines():
        if not line.startswith("|") or set(line) <= {"|", "-", " "}:
            continue
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows[1:]


class PrunExecutorContractTests(unittest.TestCase):
    def test_executor_table_lists_agy_default_and_named_opt_in_workers(self) -> None:
        rows = executors_table(SKILL.read_text(encoding="utf-8"))
        names = [row[0] for row in rows]
        self.assertEqual(
            names,
            [
                "Agy (`agy`)",
                "Claude (`claude`)",
                "Codex (`codex`)",
                "Grok (`grok`)",
                "Active session (Claude Code or Codex)",
            ],
        )
        self.assertIn("default worker", rows[0][2])
        self.assertIn("prun-worker", rows[0][2])
        self.assertIn("dispatch-task-agy.py", rows[0][2])
        self.assertIn("Only when the user names Claude", rows[1][2])
        self.assertIn("prun-worker", rows[1][2])
        self.assertIn("dispatch-task-claude.py", rows[1][2])
        self.assertIn("Only when the user names Codex", rows[2][2])
        self.assertIn("prun-worker", rows[2][2])
        self.assertIn("dispatch-task.sh", rows[2][2])
        self.assertIn("Only when the user names Grok", rows[3][2])
        self.assertIn("prun-worker", rows[3][2])
        self.assertIn("dispatch-task-grok.py", rows[3][2])
        # The coordinator's row stays, and it is never a unit.
        self.assertIn("Never a unit", rows[4][2])

    def test_mixed_invocation_and_dispatch_flags(self) -> None:
        for path, command in ((SKILL, "/prun"), (POINTER, "/prun"), (OPENAI, "$prun")):
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                for pool in ("claude", "agy claude", "claude codex grok"):
                    self.assertIn(f"{command} {pool}", text)
        text = SKILL.read_text(encoding="utf-8")
        self.assertIn("--no-balance", text)
        self.assertIn("references/claude-executor.md", text)

    def test_no_surface_spawns_a_claude_subagent(self) -> None:
        for path in (SKILL, POINTER, OPENAI):
            with self.subTest(path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"model:\s*[\"']?sonnet", text, re.I))


if __name__ == "__main__":
    unittest.main()
