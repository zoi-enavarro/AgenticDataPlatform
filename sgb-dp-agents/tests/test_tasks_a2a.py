"""Unit tests for the optional `a2a` slot key in agent.yaml (tasks.py copy of the gate)."""

from __future__ import annotations

import unittest

import tasks


def _slot(**extra) -> dict:
    slot = {
        "engine": "",
        "region": "europe-west1",
        "protected": False,
        "gateway_attached": False,
        "listings": ["dev"],
        "listing_users": ["extern.daniel.rauser@sgb-smit.group"],
        "user_authorization": True,
    }
    slot.update(extra)
    return slot


class TestA2aSlotKey(unittest.TestCase):
    def problems(self, slot: dict) -> list[str]:
        return tasks._check_environments({"dev": {"live": slot}, "prod": {}})

    def test_key_is_optional_and_off_by_default(self) -> None:
        self.assertIn("a2a", tasks.OPTIONAL_SLOT_KEYS)
        self.assertEqual(self.problems(_slot()), [])

    def test_true_and_false_are_valid(self) -> None:
        for value in (True, False):
            self.assertEqual(self.problems(_slot(a2a=value)), [], value)

    def test_must_be_boolean(self) -> None:
        self.assertEqual(self.problems(_slot(a2a="yes")), ["environments.dev.live.a2a must be true or false"])

    def test_a2a_needs_user_authorization(self) -> None:
        for slot in (_slot(a2a=True, user_authorization=False), {k: v for k, v in _slot(a2a=True).items() if k != "user_authorization"}):
            problems = self.problems(slot)
            self.assertEqual(len(problems), 1, problems)
            self.assertIn("a2a needs user_authorization: true", problems[0])


if __name__ == "__main__":
    unittest.main()
