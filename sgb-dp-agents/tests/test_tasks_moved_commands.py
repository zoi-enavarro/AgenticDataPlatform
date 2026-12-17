"""deploy, publish, rollback and verify moved to the sgb-dp-agents pipeline (sgb-dp-pipeline-templates)."""

from __future__ import annotations

import io
import unittest
from unittest.mock import patch

import tasks


class TestMovedCommands(unittest.TestCase):
    def test_each_moved_command_points_at_the_pipeline_and_fails(self) -> None:
        for command in ("deploy", "publish", "rollback", "verify"):
            with self.subTest(command), patch("sys.stdout", new_callable=io.StringIO) as printed:
                self.assertEqual(tasks.main([command, "some_agent", "--env", "dev", "--run"]), 1)
                self.assertIn("sgb-dp-agents", printed.getvalue())
                self.assertIn("has moved", printed.getvalue())

    def test_the_deploy_code_is_gone_from_tasks_py(self) -> None:
        for name in ("deploy_agent", "publish_agent", "rollback_agent", "verify_agent", "_deploy_with_agents_cli"):
            self.assertFalse(hasattr(tasks, name), name)


if __name__ == "__main__":
    unittest.main()
