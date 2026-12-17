"""Tests for the combined Stage 1 tool generate_contract_review_reports_json."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from docx_templater_mcp import server


@pytest.fixture
def local_template(tmp_path, monkeypatch):
    template = tmp_path / "template.docx"
    shutil.copy(server._bundled_template_path(), template)
    monkeypatch.setattr(server, "DEFAULT_TEMPLATE", str(template))
    monkeypatch.setattr(server, "BUCKET_NAME", None)
    return tmp_path


def _payload(lang: str = "en") -> dict:
    return {
        "output_language": lang,
        "project_info": {
            "customer": "ENetze",
            "source_documents": ["Vertrag_ENetze.pdf"],
            "introduction": "Review.",
        },
        "section_a": [
            {"nr": "1.1", "checklistenpunkt": "Liability", "fundstelle": "§5", "status": "🟢",
             "grundlage": "Checkliste", "norm": "", "freigabe": ""},
            {"nr": "1.2", "checklistenpunkt": "Penalty", "fundstelle": "§7", "status": "🔴",
             "grundlage": "Checkliste", "norm": "", "freigabe": "CEO / CFO"},
            {"nr": "1.3", "checklistenpunkt": "Warranty", "fundstelle": "§9", "status": "🔴",
             "grundlage": "Checkliste", "norm": "", "freigabe": "CEO or CFO"},
        ],
        "section_b": [
            {"nr": "1.2", "grundlage": "Checkliste", "dokument": "Vertrag_ENetze.pdf", "ort": "§7",
             "problem": "Uncapped penalty", "aktueller_text": "...", "empfehlung": "Cap at 5%", "norm": ""},
            {"nr": "1.3", "grundlage": "Checkliste", "dokument": "Vertrag_ENetze.pdf", "ort": "§9",
             "problem": "Warranty 60 months", "aktueller_text": "...", "empfehlung": "Reduce to 24", "norm": ""},
        ],
    }


def test_generates_both_reports_and_summary_locally(local_template: Path) -> None:
    result = server.generate_contract_review_reports_json(json.dumps(_payload("en")))

    lines = result.splitlines()
    assert lines[0].startswith("Word report created: ")
    assert lines[1].startswith("Internal report created: ")
    customer_path = Path(lines[0].split(": ", 1)[1])
    internal_path = Path(lines[1].split(": ", 1)[1])
    assert customer_path.exists() and "Stage1" in customer_path.name and "ENetze" in customer_path.name
    assert internal_path.exists() and internal_path.name.startswith("SGB_Internal_Stage1_ENetze_")
    assert not internal_path.name.endswith("_draft.docx")

    assert "**1 green / 2 red (3 items)**" in result
    assert "- CEO / CFO — 2 item(s) (1.2, 1.3)" in result
    assert "### Section B (compact preview — full details in Word report)" in result
    assert "| 1.2 | Uncapped penalty |" in result


def test_german_output(local_template: Path) -> None:
    result = server.generate_contract_review_reports_json(json.dumps(_payload("de")))
    assert "**1 grün / 2 rot (3 Punkte)**" in result
    assert "Freigabe erforderlich:" in result
    assert "### Sektion B" in result


def test_customer_name_resolved_from_source_documents(local_template: Path) -> None:
    payload = _payload("en")
    payload["project_info"]["customer"] = "N/A"
    result = server.generate_contract_review_reports_json(json.dumps(payload))
    assert "ENetze" in result.splitlines()[1]


def test_rejects_empty_section_a(local_template: Path) -> None:
    payload = _payload("en")
    payload["section_a"] = []
    assert server.generate_contract_review_reports_json(json.dumps(payload)) == "Error: section_a must be a non-empty array."


def test_rejects_invalid_json(local_template: Path) -> None:
    assert server.generate_contract_review_reports_json("not json").startswith("Error: invalid JSON")


def test_bucket_mode_uploads_and_cleans_up_temp_files(local_template: Path, monkeypatch) -> None:
    uploaded: list[tuple[str, str]] = []

    class FakeStorage:
        def __init__(self, bucket_name):
            self.bucket_name = bucket_name

        def upload_file(self, local_path, blob_name):
            assert Path(local_path).exists()
            uploaded.append((local_path, blob_name))

        def get_authenticated_url(self, blob_name: str) -> str:
            return f"https://storage.googleapis.com/bucket/{blob_name}?X-Goog-Signature=abc"

    import docx_templater_mcp.storage as storage_mod

    monkeypatch.setattr(server, "BUCKET_NAME", "test-bucket")
    monkeypatch.setattr(storage_mod, "delegated_storage", lambda b, h: FakeStorage(b))

    result = server.generate_contract_review_reports_json(json.dumps(_payload("en")))

    assert len(uploaded) == 2
    assert all(blob.startswith("reports/") for _, blob in uploaded)
    assert "[📄 Download Customer Word Report (SGB_Report_Stage1_ENetze_" in result
    assert "[📥 Download Internal Legal Report (SGB_Internal_Stage1_ENetze_" in result
    assert all(not Path(local).exists() for local, _ in uploaded)
    assert not list(local_template.glob("*.docx"))[1:], "no report files left beside the template"
