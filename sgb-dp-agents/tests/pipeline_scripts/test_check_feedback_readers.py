"""feedback_readers and the retired feedback.table in the pipeline's copy of the gate (agent_check.py)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import agent_check
from test_check_listing_users import TestADR014NamedUserLists

BASE = {**TestADR014NamedUserLists.BASE, "owner": "Jane Doe", "feedback": {"dataset": "agent_feedback"}}


def check_manifest(manifest: dict) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        agent_dir = Path(tmp) / "x"
        agent_dir.mkdir()
        (agent_dir / "agent.yaml").write_text("name: x", encoding="utf-8")
        with patch.object(agent_check, "read_manifest", return_value=manifest):
            return agent_check._check_manifest(agent_dir)[0]


class TestFeedbackReaders(unittest.TestCase):
    def test_no_table_and_no_readers_is_valid(self) -> None:
        self.assertEqual(check_manifest(BASE), [])

    def test_legacy_table_key_is_tolerated(self) -> None:
        self.assertEqual(check_manifest({**BASE, "feedback": {"dataset": "agent_feedback", "table": "x"}}), [])

    def test_named_readers_are_valid(self) -> None:
        self.assertEqual(check_manifest({**BASE, "feedback_readers": ["extern.omar.safi@sgb-smit.group"]}), [])

    def test_groups_and_foreign_domains_are_rejected(self) -> None:
        for bad in ("someone@gmail.com", "grp-sgb-x", "not-an-email"):
            problems = check_manifest({**BASE, "feedback_readers": [bad]})
            self.assertTrue(any("feedback_readers must be a list" in p for p in problems), (bad, problems))

    def test_duplicates_are_rejected(self) -> None:
        dup = ["a.b@sgb-smit.group", "a.b@sgb-smit.group"]
        self.assertTrue(any("must not repeat" in p for p in check_manifest({**BASE, "feedback_readers": dup})))

    def test_dataset_is_still_required(self) -> None:
        self.assertTrue(any("feedback.dataset" in p for p in check_manifest({**BASE, "feedback": {}})))


if __name__ == "__main__":
    unittest.main()
