"""Regression tests for generate_contract_review_reports_json (moved from the
agent repo's test_report_export_tool.py when rendering moved into this MCP).

Covers one shared project_info feeding both the customer and internal Stage-1
reports (found via a real HHLA test run: the model supplied one project_info
with the customer's topic/footer, and both documents ended up with it)."""

from __future__ import annotations

import json
import os
import re
import unittest

from docx import Document
from docx_templater_mcp.engine import _INTERNAL_LABELS
from docx_templater_mcp.server import (
    _extract_docx_path,
    _format_report_link,
    _parse_json_robust,
    _resolve_customer_name,
    generate_contract_review_reports_json as generate_review_reports,
)


class TestResolveCustomerName(unittest.TestCase):
    def test_uses_provided_customer_when_present(self) -> None:
        pi = {"customer": "SMA Solar Technology AG", "source_documents": ["Vertrag.pdf"]}
        self.assertEqual(_resolve_customer_name(pi), "SMA Solar Technology AG")

    def test_extracts_customer_from_source_filename_when_customer_missing(self) -> None:
        pi = {"customer": "", "source_documents": ["Vertrag_SMA_Solar_2026.pdf"]}
        self.assertEqual(_resolve_customer_name(pi), "SMA")

    def test_extracts_customer_from_source_filename_when_customer_is_na(self) -> None:
        pi = {"customer": "N/A", "source_documents": ["Angebotsanfrage_NetzeBW_v1.pdf"]}
        self.assertEqual(_resolve_customer_name(pi), "NetzeBW")


def _extract_paths(result_text: str) -> tuple[str, str]:
    """Pull customer + internal .docx paths from generate_review_reports output."""
    customer_path = ""
    internal_path = ""
    for line in result_text.splitlines():
        path = _extract_docx_path(line)
        if not path:
            continue
        lower = line.lower()
        # Prefer label on the same line; fall back to filename markers.
        if "word-bericht" in lower or "word report" in lower or "sgb_report_" in path.lower():
            customer_path = path
        elif (
            "interner bericht" in lower
            or "internal report" in lower
            or "sgb_internal_" in path.lower()
        ):
            internal_path = path
        elif not customer_path:
            customer_path = path
        elif not internal_path:
            internal_path = path
    return customer_path, internal_path


def _doc_title_paragraph(path: str) -> str:
    doc = Document(path)
    for p in doc.paragraphs:
        if p.text.strip():
            return p.text.strip()
    return ""


def _doc_footer_text(path: str) -> str:
    doc = Document(path)
    for section in doc.sections:
        for p in section.footer.paragraphs:
            if p.text.strip():
                return p.text.strip()
    return ""


def _minimal_payload(output_language: str, customer_topic: str, customer_footer: str) -> dict:
    return {
        "output_language": output_language,
        "project_info": {
            # Simulates the bug scenario: model supplies the CUSTOMER
            # report's topic/footer in the one shared project_info.
            "topic": customer_topic,
            "footer": customer_footer,
            "introduction": "Test Contract, BU: PT, Vertragsprüfung",
            "customer": "TestCo",
            "source_documents": ["Test_Contract.pdf"],
        },
        "section_a": [
            {
                "nr": "1.1",
                "checklistenpunkt": "Test item",
                "fundstelle": "Test_Contract.pdf, Clause 1",
                "status": "🔴",
                "grundlage": "Checkliste",
                "norm": "",
                "freigabe": "CEO oder CFO",
            }
        ],
        "section_b": [
            {
                "nr": "1.1",
                "grundlage": "Checkliste",
                "dokument": "Test_Contract.pdf",
                "ort": "Clause 1",
                "problem": "Test problem",
                "aktueller_text": "Test text",
                "empfehlung": "Test recommendation",
                "norm": "",
            }
        ],
    }


class TestGenerateReviewReportsProjectInfoIsolation(unittest.TestCase):
    def _run_and_check(self, output_language: str) -> None:
        labels = _INTERNAL_LABELS[output_language]
        payload = _minimal_payload(
            output_language,
            customer_topic=labels["customer_default_topic"],
            customer_footer=labels["customer_default_footer"],
        )
        result = generate_review_reports(json.dumps(payload))
        customer_path, internal_path = _extract_paths(result)
        self.assertTrue(customer_path, f"Could not find customer report path in: {result}")
        self.assertTrue(internal_path, f"Could not find internal report path in: {result}")

        try:
            customer_doc = Document(customer_path)
            customer_paragraph_texts = [p.text.strip() for p in customer_doc.paragraphs if p.text.strip()]
            self.assertTrue(
                any(labels["customer_default_topic"] in text for text in customer_paragraph_texts),
                f"Expected customer topic {labels['customer_default_topic']!r} to appear somewhere "
                f"in the customer report's paragraphs; found: {customer_paragraph_texts}",
            )
            self.assertIn(labels["customer_default_footer"], _doc_footer_text(customer_path))

            # This is the regression check: the internal report must show
            # the INTERNAL topic/footer, not the customer wording that was
            # the only thing present in the model-supplied project_info.
            self.assertEqual(_doc_title_paragraph(internal_path), labels["default_topic"])
            self.assertIn(labels["default_footer"], _doc_footer_text(internal_path))
        finally:
            for path in (customer_path, internal_path):
                if path and os.path.exists(path):
                    os.remove(path)

    def test_german_reports_get_correct_topic_and_footer_each(self) -> None:
        self._run_and_check("de")

    def test_english_reports_get_correct_topic_and_footer_each(self) -> None:
        self._run_and_check("en")


def _doc_second_paragraph(path: str) -> str:
    doc = Document(path)
    texts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    for text in texts[1:]:
        if not text.startswith("Customer:") and not text.startswith("Kunde:"):
            return text
    return ""


class TestGenerateReviewReportsInternalIntroductionOverride(unittest.TestCase):
    def test_internal_introduction_used_only_for_internal_report(self) -> None:
        payload = _minimal_payload(
            "en",
            customer_topic=_INTERNAL_LABELS["en"]["customer_default_topic"],
            customer_footer=_INTERNAL_LABELS["en"]["customer_default_footer"],
        )
        payload["project_info"]["introduction"] = "Test Contract, BU: LPT, Contract Review"
        payload["project_info"]["internal_introduction"] = (
            "Test Contract, BU: LPT, Contract Review, "
            "Contract value: ~€1-5M, Quantity: 2 units"
        )

        result = generate_review_reports(json.dumps(payload))
        customer_path, internal_path = _extract_paths(result)
        self.assertTrue(customer_path)
        self.assertTrue(internal_path)

        try:
            self.assertEqual(
                _doc_second_paragraph(customer_path),
                "Test Contract, BU: LPT, Contract Review",
            )
            self.assertEqual(
                _doc_second_paragraph(internal_path),
                "Test Contract, BU: LPT, Contract Review, "
                "Contract value: ~€1-5M, Quantity: 2 units",
            )
        finally:
            for path in (customer_path, internal_path):
                if path and os.path.exists(path):
                    os.remove(path)

    def test_internal_introduction_omitted_falls_back_to_shared_introduction(self) -> None:
        payload = _minimal_payload(
            "en",
            customer_topic=_INTERNAL_LABELS["en"]["customer_default_topic"],
            customer_footer=_INTERNAL_LABELS["en"]["customer_default_footer"],
        )
        payload["project_info"]["introduction"] = "Test Contract, BU: LPT, Contract Review"
        # No internal_introduction key present.

        result = generate_review_reports(json.dumps(payload))
        customer_path, internal_path = _extract_paths(result)
        self.assertTrue(customer_path)
        self.assertTrue(internal_path)

        try:
            self.assertEqual(
                _doc_second_paragraph(customer_path),
                "Test Contract, BU: LPT, Contract Review",
            )
            self.assertEqual(
                _doc_second_paragraph(internal_path),
                "Test Contract, BU: LPT, Contract Review",
            )
        finally:
            for path in (customer_path, internal_path):
                if path and os.path.exists(path):
                    os.remove(path)


class TestGenerateReviewReportsPendingCountLine(unittest.TestCase):
    """PT items deferred via the checklist's Stage column are emitted with
    status '⚪' at Stage 1 (see contract_review.md, Stage 1 step 3). The
    green/red count line must call these out explicitly instead of silently
    folding them into the total, which previously made counts not add up
    (e.g. '8 green / 15 red (30 items)' when 8+15 != 30)."""

    def _payload_with_pending_row(self, output_language: str) -> dict:
        labels = _INTERNAL_LABELS[output_language]
        payload = _minimal_payload(
            output_language,
            customer_topic=labels["customer_default_topic"],
            customer_footer=labels["customer_default_footer"],
        )
        payload["section_a"].append(
            {
                "nr": "1.2",
                "checklistenpunkt": "Deferred item",
                "fundstelle": "Not in scope at Stage 1 — evaluated at Stage 2",
                "status": "⚪",
                "grundlage": "Checkliste",
                "norm": "",
                "freigabe": "—",
            }
        )
        return payload

    def _run_and_extract_count_line(self, output_language: str) -> str:
        payload = self._payload_with_pending_row(output_language)
        result = generate_review_reports(json.dumps(payload))
        customer_path, internal_path = _extract_paths(result)
        try:
            for line in result.splitlines():
                if re.search(r"\d+\s*(green|grün)", line):
                    return line
            return ""
        finally:
            for path in (customer_path, internal_path):
                if path and os.path.exists(path):
                    os.remove(path)

    def test_count_line_matches_output_language(self) -> None:
        # For a German (output_language="de") review, the chat reply's count line
        # must be in German. For English, it must be in English.
        for output_language in ("en", "de"):
            with self.subTest(output_language=output_language):
                line = self._run_and_extract_count_line(output_language)
                if output_language == "de":
                    self.assertIn("0 grün", line)
                    self.assertIn("1 rot", line)
                    self.assertIn("1 noch nicht bewertet", line)
                    self.assertIn("2 Punkte", line)
                    self.assertNotIn("green", line)
                    self.assertNotIn("red", line)
                else:
                    self.assertIn("0 green", line)
                    self.assertIn("1 red", line)
                    self.assertIn("1 not yet evaluated", line)
                    self.assertIn("2 items", line)
                    self.assertNotIn("grün", line)
                    self.assertNotIn("rot", line)

    def test_count_line_unchanged_when_no_pending_rows(self) -> None:
        payload = _minimal_payload(
            "en",
            customer_topic=_INTERNAL_LABELS["en"]["customer_default_topic"],
            customer_footer=_INTERNAL_LABELS["en"]["customer_default_footer"],
        )
        result = generate_review_reports(json.dumps(payload))
        customer_path, internal_path = _extract_paths(result)
        try:
            self.assertNotIn("not yet evaluated", result)
        finally:
            for path in (customer_path, internal_path):
                if path and os.path.exists(path):
                    os.remove(path)

    def test_escalation_header_and_section_b_headers_match_output_language(self) -> None:
        # German output language must result in German headers/titles
        payload = self._payload_with_pending_row("de")
        result = generate_review_reports(json.dumps(payload))
        customer_path, internal_path = _extract_paths(result)
        try:
            self.assertIn("Freigabe erforderlich:", result)
            self.assertNotIn("Approval needed:", result)
            self.assertIn("### Sektion B (Kompakte Vorschau — vollständige Details im Word-Bericht)", result)
            self.assertIn("| Nr. | Problem (kurz) |", result)
        finally:
            for path in (customer_path, internal_path):
                if path and os.path.exists(path):
                    os.remove(path)


class TestFormatReportLink(unittest.TestCase):
    def test_format_report_link_creates_markdown_hyperlink_for_urls(self) -> None:
        signed_url = (
            "https://storage.googleapis.com/agents-legal_agent-output/reports/SGB_Report_Stage1_EON_20260915_144934.docx"
            "?GoogleAccessId=service-account%40project.iam.gserviceaccount.com&Expires=1757954974&Signature=abcdef123456"
        )
        formatted = _format_report_link("Word report created", signed_url)
        expected = (
            "[📄 Download Customer Word Report (SGB_Report_Stage1_EON_20260915_144934.docx)]"
            "(https://storage.cloud.google.com/agents-legal_agent-output/reports/SGB_Report_Stage1_EON_20260915_144934.docx) "
            "([Direct Link](https://storage.googleapis.com/agents-legal_agent-output/reports/SGB_Report_Stage1_EON_20260915_144934.docx"
            "?GoogleAccessId=service-account%40project.iam.gserviceaccount.com&Expires=1757954974&Signature=abcdef123456))"
        )
        self.assertEqual(formatted, expected)

    def test_format_report_link_leaves_local_paths_as_plain_text(self) -> None:
        local_path = "/tmp/reports/SGB_Report_Stage1_EON_20260915_144934.docx"
        formatted = _format_report_link("Word report created", local_path)
        self.assertEqual(formatted, "Word report created: /tmp/reports/SGB_Report_Stage1_EON_20260915_144934.docx")

    def test_format_report_link_bilingual_and_both_reports(self) -> None:
        customer_url = "https://storage.googleapis.com/bucket/reports/SGB_Report_Stage1.docx?token=123"
        internal_url = "https://storage.googleapis.com/bucket/reports/SGB_Internal_Stage1.docx?token=123"

        # English customer report
        res_en_cust = _format_report_link("Word report created", customer_url, is_internal=False, lang="en")
        self.assertIn("[📄 Download Customer Word Report (SGB_Report_Stage1.docx)]", res_en_cust)
        self.assertIn("(https://storage.cloud.google.com/bucket/reports/SGB_Report_Stage1.docx)", res_en_cust)
        self.assertIn("([Direct Link](https://storage.googleapis.com/bucket/reports/SGB_Report_Stage1.docx?token=123))", res_en_cust)

        # German internal report
        res_de_int = _format_report_link("Internal report created", internal_url, is_internal=True, lang="de")
        self.assertIn("[📥 Internen Prüfbericht herunterladen (SGB_Internal_Stage1.docx)]", res_de_int)
        self.assertIn("(https://storage.cloud.google.com/bucket/reports/SGB_Internal_Stage1.docx)", res_de_int)
        self.assertIn("([Direktlink](https://storage.googleapis.com/bucket/reports/SGB_Internal_Stage1.docx?token=123))", res_de_int)

    def test_format_report_link_option_a_authenticated_urls_only(self) -> None:
        import docx_templater_mcp.server as server_mod
        from unittest.mock import patch

        customer_url = "https://storage.googleapis.com/bucket/reports/SGB_Report_Stage1.docx?token=123"
        with patch.object(server_mod, "USE_AUTHENTICATED_URLS", True):
            res_en_cust = _format_report_link("Word report created", customer_url, is_internal=False, lang="en")
            self.assertEqual(
                res_en_cust,
                "[📄 Download Customer Word Report (SGB_Report_Stage1.docx)](https://storage.cloud.google.com/bucket/reports/SGB_Report_Stage1.docx)"
            )



class TestExtractDocxPath(unittest.TestCase):
    def test_extract_docx_path_preserves_signed_url_query_parameters(self) -> None:
        signed_url_msg = (
            "Successfully generated report. Signed Link (expires in 60m):\n"
            "https://storage.googleapis.com/agents-legal_agent-output/reports/SGB_Report_Stage1_EON_20260915_144934.docx"
            "?GoogleAccessId=service-account%40project.iam.gserviceaccount.com&Expires=1757954974&Signature=abcdef123456"
        )
        extracted = _extract_docx_path(signed_url_msg)
        self.assertEqual(
            extracted,
            "https://storage.googleapis.com/agents-legal_agent-output/reports/SGB_Report_Stage1_EON_20260915_144934.docx"
            "?GoogleAccessId=service-account%40project.iam.gserviceaccount.com&Expires=1757954974&Signature=abcdef123456",
        )

    def test_extract_docx_path_extracts_url_from_markdown_hyperlink(self) -> None:
        md_link_msg = (
            "Word report created: [https://storage.googleapis.com/agents-legal_agent-output/reports/SGB_Report_Stage1_EON_20260915_144934.docx]"
            "(https://storage.googleapis.com/agents-legal_agent-output/reports/SGB_Report_Stage1_EON_20260915_144934.docx"
            "?GoogleAccessId=service-account%40project.iam.gserviceaccount.com&Expires=1757954974&Signature=abcdef123456)"
        )
        extracted = _extract_docx_path(md_link_msg)
        self.assertEqual(
            extracted,
            "https://storage.googleapis.com/agents-legal_agent-output/reports/SGB_Report_Stage1_EON_20260915_144934.docx"
            "?GoogleAccessId=service-account%40project.iam.gserviceaccount.com&Expires=1757954974&Signature=abcdef123456",
        )


class TestParseJsonRobust(unittest.TestCase):
    def test_parses_happy_path_json(self) -> None:
        raw = '{"output_language": "en", "section_a": [{"nr": "1"}]}'
        data, err = _parse_json_robust(raw)
        self.assertIsNone(err)
        self.assertEqual(data.get("output_language"), "en")

    def test_strips_markdown_code_fences(self) -> None:
        raw = "```json\n{\n  \"output_language\": \"de\"\n}\n```"
        data, err = _parse_json_robust(raw)
        self.assertIsNone(err)
        self.assertEqual(data.get("output_language"), "de")

    def test_handles_unescaped_newlines_in_strings(self) -> None:
        raw = '{"project_info": {"introduction": "Line 1\nLine 2"}}'
        data, err = _parse_json_robust(raw)
        self.assertIsNone(err)
        self.assertEqual(data["project_info"]["introduction"], "Line 1\nLine 2")

    def test_handles_trailing_commas(self) -> None:
        raw = '{"output_language": "en", "section_a": [{"nr": "1"},],}'
        data, err = _parse_json_robust(raw)
        self.assertIsNone(err)
        self.assertEqual(data.get("output_language"), "en")

    def test_handles_python_dict_literal(self) -> None:
        raw = "{'output_language': 'en', 'section_a': [{'nr': '1'}]}"
        data, err = _parse_json_robust(raw)
        self.assertIsNone(err)
        self.assertEqual(data.get("output_language"), "en")


if __name__ == "__main__":
    unittest.main()
