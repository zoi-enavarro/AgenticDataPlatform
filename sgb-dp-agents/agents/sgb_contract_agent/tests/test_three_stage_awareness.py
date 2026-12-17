"""The agent must always know it has three stages: every description of it names Stage 1, 2 and 3."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parents[1]
_PKG = _ROOT / "sgb_contract_agent"
PROMPT = (_PKG / "instructions" / "contract_review.md").read_text(encoding="utf-8")


def _names_all_three(text: str) -> bool:
    return all(re.search(rf"Stage {n}\b", text) for n in (1, 2, 3))


class TestThreeStageAwareness(unittest.TestCase):
    def test_prompt_opens_with_the_three_stage_lifecycle(self) -> None:
        intro = PROMPT[: PROMPT.index("## Stage Detection")]
        self.assertIn("three stages", intro)
        self.assertTrue(_names_all_three(intro), intro)

    def test_both_greetings_explain_the_three_stages(self) -> None:
        start = PROMPT.index("**English version:**")
        middle = PROMPT.index("**German version:**")
        end = PROMPT.index("Stop and wait for the user's reply.")
        english, german = PROMPT[start:middle], PROMPT[middle:end]
        self.assertTrue(_names_all_three(english))
        self.assertIn("final checklist", english)
        self.assertTrue(_names_all_three(german))
        self.assertIn("finale Checkliste", german)

    def test_adk_agent_description_names_three_stages(self) -> None:
        source = (_PKG / "agent.py").read_text(encoding="utf-8")
        description = source[source.index("description=(") : source.index("instruction=INSTRUCTION")]
        self.assertTrue(_names_all_three(description), description)

    def test_manifest_names_three_stages(self) -> None:
        manifest = yaml.safe_load((_ROOT / "agent.yaml").read_text(encoding="utf-8"))
        self.assertTrue(_names_all_three(manifest["description"]), manifest["description"])


if __name__ == "__main__":
    unittest.main()
