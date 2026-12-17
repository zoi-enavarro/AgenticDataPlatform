"""report_labels._INTERNAL_LABELS must match what the DOCX MCP writes."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from sgb_contract_agent.report_labels import _INTERNAL_LABELS

_PARSER_KEYS = (
    "sec_a_headers",
    "sec_a_headers_v2",
    "sec_b_headers",
    "section_a_title",
    "section_a_title_v2",
    "section_b_title",
    "section_b_title_v2",
    "section_c_title",
)

# Sibling checkout of sgb-dp-mcp (see docs/DEPLOYMENT.md); the drift check is
# skipped when it isn't present.
_MCP_ENGINE = (
    Path(__file__).resolve().parents[4]
    / "sgb-dp-mcp" / "mcp" / "sgb-docx-templater-mcp" / "src" / "docx_templater_mcp" / "engine.py"
)


class TestReportLabels(unittest.TestCase):
    def test_parser_keys_present_for_both_languages(self) -> None:
        for lang in ("de", "en"):
            for key in _PARSER_KEYS:
                with self.subTest(lang=lang, key=key):
                    self.assertTrue(_INTERNAL_LABELS[lang].get(key), f"{lang}.{key} missing")

    def test_section_a_headers_use_responsibility_label(self) -> None:
        self.assertIn("Zuständigkeit / Freigabe", _INTERNAL_LABELS["de"]["sec_a_headers"])
        self.assertIn("Zuständigkeit / Freigabe", _INTERNAL_LABELS["de"]["sec_a_headers_v2"])
        self.assertIn("Responsible / Approval", _INTERNAL_LABELS["en"]["sec_a_headers"])
        self.assertIn("Responsible / Approval", _INTERNAL_LABELS["en"]["sec_a_headers_v2"])

    @unittest.skipUnless(_MCP_ENGINE.is_file(), "sgb-dp-mcp checkout not found next to this repo")
    def test_matches_mcp_engine_copy(self) -> None:
        src = _MCP_ENGINE.read_text(encoding="utf-8")
        node = next(
            n for n in ast.parse(src).body
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "_INTERNAL_LABELS"
        )
        self.assertEqual(ast.literal_eval(node.value), _INTERNAL_LABELS)


if __name__ == "__main__":
    unittest.main()


