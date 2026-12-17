"""feedback_readers in agent.yaml (named users who may read the agent's feedback rows) and the shared log name."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tasks
from tests.test_tasks_pipeline_only import TestADR014NamedUserLists

BASE = {**TestADR014NamedUserLists.BASE, "owner": "Jane Doe", "feedback": {"dataset": "agent_feedback"}}


def check_manifest(manifest: dict) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        agent_dir = Path(tmp) / "x"
        agent_dir.mkdir()
        (agent_dir / "agent.yaml").write_text("name: x", encoding="utf-8")
        with patch.object(tasks, "read_manifest", return_value=manifest):
            return tasks._check_manifest(agent_dir)[0]


class TestFeedbackReaders(unittest.TestCase):
    def test_no_table_and_no_readers_is_valid(self) -> None:
        self.assertEqual(check_manifest(BASE), [])

    def test_legacy_table_key_is_tolerated(self) -> None:
        self.assertEqual(check_manifest({**BASE, "feedback": {"dataset": "agent_feedback", "table": "x"}}), [])

    def test_named_readers_are_valid(self) -> None:
        self.assertEqual(check_manifest({**BASE, "feedback_readers": ["extern.omar.safi@sgb-smit.group"]}), [])

    def test_groups_and_foreign_domains_are_rejected(self) -> None:
        for bad in ("grp-sgb-x@sgb-smit.group.example", "someone@gmail.com", "not-an-email"):
            problems = check_manifest({**BASE, "feedback_readers": [bad]})
            self.assertTrue(any("feedback_readers must be a list" in p for p in problems), (bad, problems))

    def test_readers_must_be_a_list_and_unique(self) -> None:
        self.assertTrue(check_manifest({**BASE, "feedback_readers": "a@sgb-smit.group"}))
        dup = ["a.b@sgb-smit.group", "a.b@sgb-smit.group"]
        self.assertTrue(any("must not repeat" in p for p in check_manifest({**BASE, "feedback_readers": dup})))

    def test_dataset_is_still_required(self) -> None:
        self.assertTrue(any("feedback.dataset" in p for p in check_manifest({**BASE, "feedback": {}})))


class TestFeedbackWiring(unittest.TestCase):
    def wired(self, text: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            agent_dir = Path(tmp) / "x"
            (agent_dir / "x").mkdir(parents=True)
            (agent_dir / "x" / "agent.py").write_text(text, encoding="utf-8")
            return tasks._check_feedback_wired(agent_dir)

    def test_with_feedback_is_enough(self) -> None:
        self.assertEqual(self.wired('from sgb_agent_monitoring import with_feedback\nroot_agent = with_feedback(root_agent, agent_name="x", agent_version="1")'), [])

    def test_missing_with_feedback_fails(self) -> None:
        self.assertTrue(self.wired("root_agent = 1"))

    def test_library_name_in_comment_only_fails(self) -> None:
        self.assertTrue(self.wired("# sgb_agent_monitoring\nwith_feedback(a)"))

    def test_legacy_name_is_accepted(self) -> None:
        self.assertEqual(self.wired("from sgb_agent_feedback import with_feedback\nwith_feedback(a)"), [])

    def test_own_log_name_fails(self) -> None:
        text = 'from sgb_agent_monitoring import with_feedback\nwith_feedback(a)\nlogging.Client().logger("sgb-agent-feedback-x").log_struct({})'
        self.assertTrue(any("own feedback log name" in p for p in self.wired(text)))


if __name__ == "__main__":
    unittest.main()
