"""Tests for server payload normalization in docx_templater_mcp.server."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from docx_templater_mcp.server import _normalize_internal_payload


def test_normalize_internal_payload_checkliste_english() -> None:
    payload = {
        "output_language": "en",
        "project_info": {},
        "section_a": [
            {"nr": "1", "grundlage": "Checkliste", "status": "🟢"},
            {"nr": "2", "grundlage": "Checkliste + Law", "status": "🔴"},
        ],
        "section_b": [
            {"nr": "2", "grundlage": "Checkliste + Law", "status": "🔴"},
        ],
        "section_c": [
            {"nr": "1", "grundlage": "Checkliste", "status": "🟢"},
        ],
    }
    
    normalized = _normalize_internal_payload(payload)
    
    assert normalized["section_a"][0]["grundlage"] == "Checklist"
    assert normalized["section_a"][1]["grundlage"] == "Checklist + Law"
    
    assert normalized["section_b"][0]["grundlage"] == "Checklist + Law"
    
    assert normalized["section_c"][0]["grundlage"] == "Checklist"


def test_normalize_internal_payload_checkliste_german_untouched() -> None:
    payload = {
        "output_language": "de",
        "project_info": {},
        "section_a": [
            {"nr": "1", "grundlage": "Checkliste", "status": "🟢"},
            {"nr": "2", "grundlage": "Checkliste + Law", "status": "🔴"},
        ],
        "section_b": [
            {"nr": "2", "grundlage": "Checkliste + Law", "status": "🔴"},
        ],
        "section_c": [
            {"nr": "1", "grundlage": "Checkliste", "status": "🟢"},
        ],
    }
    
    normalized = _normalize_internal_payload(payload)
    
    assert normalized["section_a"][0]["grundlage"] == "Checkliste"
    assert normalized["section_a"][1]["grundlage"] == "Checkliste + Law"
    
    assert normalized["section_b"][0]["grundlage"] == "Checkliste + Law"
    
    assert normalized["section_c"][0]["grundlage"] == "Checkliste"
