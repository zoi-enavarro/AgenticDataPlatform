"""Report table labels (de/en) used to parse previously generated reports.

Copy of `_INTERNAL_LABELS` in sgb-dp-mcp's docx_templater_mcp/engine.py. The MCP
writes these headers; the agent reads uploaded reports back locally, so the two
copies must match (tests/test_report_labels.py checks the keys it relies on)."""

_INTERNAL_LABELS = {
    "de": {
        "created_at": "Erstellt am:",
        "section_a_title": "Section A — Checklisten-Übersicht",
        "section_b_title": "Section B — Abweichungen und Empfehlungen",
        "default_topic": "SGB - Interner Prüfbericht",
        "default_footer": "SGB-SMIT - interner Pruefbericht (vertraulich)",
        "customer_default_topic": "SGB - Verhandlungsvorschlaege",
        "customer_default_footer": "SGB-SMIT - Verhandlungsvorschläge (vertraulich)",
        "sec_a_headers": [
            "Nr.", "Checklistenpunkt", "Fundstelle (Dok. + Ziff.)", "Status",
            "Grundlage", "Norm", "Zuständigkeit / Freigabe",
        ],
        "sec_b_headers": [
            "Nr.", "Grundlage", "Dokument", "Ort", "Problem (kurz)",
            "Aktueller Text (kurz)", "Empfohlene Formulierung", "Norm",
        ],
        "section_a_title_v2": "Section A — Aktualisierte Checkliste (Nachverhandlung)",
        "section_b_title_v2": "Section B — Abweichungen der ursprünglichen Prüfung",
        "section_c_title": "Section C — Bisherige Checkliste",
        "iteration_label": "Durchlauf:",
        "sec_a_headers_v2": [
            "Nr.", "Checklistenpunkt", "Fundstelle (Dok. + Ziff.)", "Status (vorher)",
            "Status", "Grundlage", "Abweichung (Sek. B)", "Zuständigkeit / Freigabe",
            "Änderungsbeleg (bei Statuswechsel)",
        ],
        "link_to_section_b": "→ Sek. B, Nr. {nr}",
        "document_group": "Zu Dokument:",
        "source_documents_title": "Verwendete Dokumente:",
        "customer_headers": ["Pos.", "N°.", "Verweis auf:", "Kommentar / Vorschlag:"],
        "intro_heading": "Einleitung und Argumentation",
        "subject_label": "Bezug",
        "customer_label": "Kunde",
    },
    "en": {
        "created_at": "Created:",
        "section_a_title": "Section A — Checklist Overview",
        "section_b_title": "Section B — Deviations and Recommendations",
        "default_topic": "SGB - Internal Review Report",
        "default_footer": "SGB-SMIT - internal review report (confidential)",
        "customer_default_topic": "SGB - Negotiation Proposals",
        "customer_default_footer": "SGB-SMIT - negotiation proposals (confidential)",
        "sec_a_headers": [
            "No.", "Checklist item", "Reference (doc + clause)", "Status",
            "Basis", "Statute", "Responsible / Approval",
        ],
        "sec_b_headers": [
            "No.", "Basis", "Document", "Location", "Issue (short)",
            "Current text (short)", "Recommended wording", "Statute",
        ],
        "section_a_title_v2": "Section A — Updated Checklist (Follow-up Review)",
        "section_b_title_v2": "Section B — Deviations from Initial Review",
        "section_c_title": "Section C — Previous Checklist",
        "iteration_label": "Iteration:",
        "sec_a_headers_v2": [
            "No.", "Checklist item", "Reference (doc + clause)", "Status (previous)",
            "Status", "Basis", "Deviation (Sec. B)", "Responsible / Approval",
            "Change evidence (on status change)",
        ],
        "link_to_section_b": "→ Sec. B, No. {nr}",
        "document_group": "Document:",
        "source_documents_title": "Source documents:",
        "customer_headers": ["Pos.", "N°.", "Reference:", "Comment / Proposed Change:"],
        "intro_heading": "Introduction and Reasoning",
        "subject_label": "Subject",
        "customer_label": "Customer",
    },
}


from typing import Any


def extract_report_labels(lang: str = "de") -> dict[str, Any]:
    """Returns the internal label dictionary for the requested language."""
    return _INTERNAL_LABELS.get(lang, _INTERNAL_LABELS["de"])


def determine_stage(report_data: dict[str, Any]) -> int:
    """Determines the report stage (1, 2, or 3) from report data dictionary."""
    if report_data.get("iteration", 1) > 1 or "section_a_v2" in report_data:
        return 2
    return 1


def generate_report_filename(doc_type: str = "internal", stage: int = 1, lang: str = "de") -> str:
    """Generates standard report filename based on doc_type, stage, and language."""
    prefix = "SGB-SMIT_Pruefbericht" if lang == "de" else "SGB-SMIT_Review_Report"
    return f"{prefix}_Stage{stage}.docx"


def validate_stage_labels(labels: dict[str, Any]) -> bool:
    """Validates that a label dictionary contains required keys."""
    required = ["section_a_title", "sec_a_headers"]
    return all(k in labels for k in required)

