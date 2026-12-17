"""ADR-011 wiring check accepts the monitoring library under its new and its legacy import name."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents" / "scripts"))

import agent_check  # noqa: E402


def _problems(agent_py: str | None) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        agent_dir = Path(tmp) / "demo_agent"
        (agent_dir / "demo_agent").mkdir(parents=True)
        if agent_py is not None:
            (agent_dir / "demo_agent" / "agent.py").write_text(agent_py, encoding="utf-8")
        return agent_check._check_feedback_wired(agent_dir)


class FeedbackWiredTest(unittest.TestCase):
    def test_new_import_name_passes(self):
        self.assertEqual(_problems("from sgb_agent_monitoring import with_feedback\nwith_feedback(root_agent)\n"), [])

    def test_legacy_import_name_passes(self):
        self.assertEqual(_problems("from sgb_agent_feedback import with_feedback\nwith_feedback(root_agent)\n"), [])

    def test_only_listed_library_names_pass(self):
        for name in agent_check._MONITORING_LIBS:
            self.assertEqual(_problems(f"from {name} import with_feedback\nwith_feedback(root_agent)\n"), [], name)
        self.assertEqual(len(_problems("from sgb_agent_other import with_feedback\nwith_feedback(root_agent)\n")), 1)

    def test_missing_call_fails_and_names_new_library(self):
        problems = _problems("root_agent = None\n")
        self.assertEqual(len(problems), 1)
        self.assertIn("sgb_agent_monitoring", problems[0])

    def test_library_name_in_comment_only_fails(self):
        text = "# use sgb_agent_monitoring\nwith_feedback(root_agent)\n"
        self.assertEqual(len(_problems(text)), 1)

    def test_call_without_library_import_fails(self):
        self.assertEqual(len(_problems("from other import with_feedback\nwith_feedback(root_agent)\n")), 1)

    def test_own_log_name_fails(self):
        text = "from sgb_agent_monitoring import with_feedback\nwith_feedback(root_agent)\n_LOG_NAME = 'x'\n"
        problems = _problems(text)
        self.assertEqual(len(problems), 1)
        self.assertIn("own feedback log name", problems[0])

    def test_missing_agent_file_is_not_reported_here(self):
        self.assertEqual(_problems(None), [])


if __name__ == "__main__":
    unittest.main()
