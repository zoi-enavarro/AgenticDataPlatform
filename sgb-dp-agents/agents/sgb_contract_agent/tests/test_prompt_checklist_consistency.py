"""The prompt must not redefine checklist sub-items: their meaning comes from the loaded checklist only."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from scripts.agent_bootstrap import register_agent_package  # noqa: E402

register_agent_package()

_PKG = _REPO / "sgb_contract_agent"
PROMPT = (_PKG / "instructions" / "contract_review.md").read_text(encoding="utf-8")

# A line such as "- `1.1.6.1`: Defect notification period" gives a sub-item its own meaning.
_SUBITEM_DEFINITION = re.compile(r"`\d+\.\d+\.\d+\.\d+`\s*:")


class TestPromptDoesNotRedefineSubItems(unittest.TestCase):
    def test_no_hardcoded_sub_item_meanings(self) -> None:
        self.assertEqual(_SUBITEM_DEFINITION.findall(PROMPT), [])

    def test_prompt_points_to_the_loaded_checklist_for_sub_item_meaning(self) -> None:
        self.assertIn("take each sub-item's question verbatim from the loaded checklist", PROMPT)


class TestWorkflowPackageImports(unittest.TestCase):
    """The factory layout requires `workflow/`; it must import cleanly (it imported a symbol that no longer existed)."""

    def test_workflow_package_imports(self) -> None:
        import importlib

        importlib.import_module("sgb_contract_agent.workflow")


if __name__ == "__main__":
    unittest.main()
