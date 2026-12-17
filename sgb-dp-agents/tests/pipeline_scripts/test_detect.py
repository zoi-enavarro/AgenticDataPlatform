"""detect: which agent did the last commit (or the pull request) change?"""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import agent_deploy


def _git(paths: list[str], returncode: int = 0):
    return type("R", (), {"stdout": "\n".join(paths), "returncode": returncode})()


class TestChangedAgents(unittest.TestCase):
    def test_only_files_inside_an_agent_folder_count(self) -> None:
        paths = ["agents/a/x.py", "agents/b/y/z.py", "agents/README.md", "libs/l/x.py", "tasks.py", "docs/q.md"]
        self.assertEqual(agent_deploy.changed_agents(paths), ["a", "b"])

    def test_windows_separators_are_understood(self) -> None:
        self.assertEqual(agent_deploy.changed_agents([chr(92).join(["agents", "a", "x.py"])]), ["a"])


class TestDetect(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.agents = Path(self.temp.name) / "agents"
        for name in ("a", "b"):
            (self.agents / name).mkdir(parents=True)
            (self.agents / name / "agent.yaml").write_text("name: x", encoding="utf-8")
        for patcher in (patch.object(agent_deploy, "AGENTS_DIR", self.agents),
                        patch.object(agent_deploy, "ROOT", Path(self.temp.name)),
                        patch.object(agent_deploy.shutil, "which", return_value="git")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def detect(self, paths: list[str], returncode: int = 0) -> tuple[int, str]:
        with patch.object(agent_deploy.subprocess, "run", return_value=_git(paths, returncode)), \
                patch("sys.stdout", new_callable=io.StringIO) as printed:
            return agent_deploy.detect_agent(), printed.getvalue()

    def test_one_changed_agent_is_published_as_a_pipeline_variable(self) -> None:
        result, printed = self.detect(["agents/a/agent.yaml", "docs/x.md"])
        self.assertEqual(result, 0)
        self.assertIn("##vso[task.setvariable variable=AGENT]a", printed)
        self.assertIn("SKIP_DEPLOY]false", printed)
        self.assertIn("variable=HasDeployableChange;isOutput=true]true", printed)

    def test_no_agent_changed_skips_the_deploy_and_stays_green(self) -> None:
        result, printed = self.detect(["tasks.py", "docs/x.md"])
        self.assertEqual(result, 0)
        self.assertIn("SKIP_DEPLOY]true", printed)
        self.assertIn("variable=HasDeployableChange;isOutput=true]false", printed)
        self.assertNotIn("variable=AGENT]", printed)

    def test_several_agents_skip_deploy_and_warn(self) -> None:
        result, printed = self.detect(["agents/a/x.py", "agents/b/y.py"])
        self.assertEqual(result, 0)
        self.assertIn("SKIP_DEPLOY]true", printed)
        self.assertIn("variable=HasDeployableChange;isOutput=true]false", printed)
        self.assertIn("several agents", printed)

    def test_secondary_agent_env_only_changes_do_not_block_primary_agent(self) -> None:
        result, printed = self.detect(["agents/a/fast_api_app.py", "agents/b/deploy/dev.env", "agents/b/deploy/prod.env"])
        self.assertEqual(result, 0)
        self.assertIn("##vso[task.setvariable variable=AGENT]a", printed)
        self.assertIn("SKIP_DEPLOY]false", printed)

    def test_a_folder_without_agent_yaml_is_not_an_agent(self) -> None:
        result, printed = self.detect(["agents/not_an_agent/x.py"])
        self.assertEqual(result, 0)
        self.assertIn("SKIP_DEPLOY]true", printed)

    def test_a_failing_diff_stops_the_run(self) -> None:
        result, printed = self.detect([], returncode=128)
        self.assertEqual(result, 1)
        self.assertIn("fetchDepth", printed)

    def test_the_command_line_has_a_detect_command(self) -> None:
        with patch.object(agent_deploy, "detect_agent", return_value=0) as detect:
            self.assertEqual(agent_deploy.main(["detect"]), 0)
        detect.assert_called_once()


if __name__ == "__main__":
    unittest.main()
