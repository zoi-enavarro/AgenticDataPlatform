"""ADR-014 named-user sharing and schema deprecation tests for scripts/generate_fact_sheet.py."""

from __future__ import annotations

import warnings
from pathlib import Path

import docx
import pytest
import yaml
from pydantic import ValidationError

from scripts.generate_fact_sheet import FactSheetSchema, generate_fact_sheet


def _load_contract_fact_sheet() -> dict:
    path = Path("agents/sgb_contract_agent/fact_sheet.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _extract_docx_text(docx_path: Path) -> str:
    doc = docx.Document(str(docx_path))
    parts = [p.text for p in doc.paragraphs if p.text]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.extend(p.text for p in cell.paragraphs if p.text)
    return "\n".join(parts)


def test_sso_access_group_field_is_marked_deprecated() -> None:
    field_info = FactSheetSchema.model_fields["sso_access_group"]
    assert field_info.deprecated
    schema_prop = FactSheetSchema.model_json_schema()["properties"]["sso_access_group"]
    assert schema_prop.get("deprecated") is True


def test_sso_access_group_emits_deprecation_warning_when_set() -> None:
    data = _load_contract_fact_sheet()
    data["sso_access_group"] = "grp-sgb-legal-contract-review"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        model = FactSheetSchema(**data)
    assert model.sso_access_group == "grp-sgb-legal-contract-review"
    assert any(issubclass(w.category, DeprecationWarning) and "ADR-014" in str(w.message) for w in caught)


def test_listing_users_accepts_valid_named_sgb_smit_emails_and_renders_en_de(tmp_path: Path) -> None:
    data = _load_contract_fact_sheet()
    data["listing_users"] = [
        "bernhard.kuehn@sgb-smit.group",
        "extern.daniel.rauser@sgb-smit.group",
    ]
    model = FactSheetSchema(**data)
    assert model.listing_users == [
        "bernhard.kuehn@sgb-smit.group",
        "extern.daniel.rauser@sgb-smit.group",
    ]

    agent_dir = tmp_path / "sample_agent"
    agent_dir.mkdir()
    (agent_dir / "fact_sheet.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    en_docx = tmp_path / "out_en.docx"
    assert generate_fact_sheet(agent_dir, en_docx, lang="en") is True
    en_text = _extract_docx_text(en_docx)
    assert "Authorized Users" in en_text
    assert "bernhard.kuehn@sgb-smit.group" in en_text
    assert "extern.daniel.rauser@sgb-smit.group" in en_text

    (agent_dir / "fact_sheet.de.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    de_docx = tmp_path / "out_de.docx"
    assert generate_fact_sheet(agent_dir, de_docx, lang="de") is True
    de_text = _extract_docx_text(de_docx)
    assert "Benannte Zugriffsnutzer" in de_text
    assert "Authorized Users" not in de_text
    assert "bernhard.kuehn@sgb-smit.group" in de_text


@pytest.mark.parametrize(
    "bad_users",
    [
        [],
        ["user@sgb-trafo.de"],
        ["user@example.com"],
        ["grp-sgb-legal@sgb-smit.group"],
        ["not-an-email"],
        ["bernhard.kuehn@sgb-smit.group", "Bernhard.Kuehn@sgb-smit.group"],
    ],
)
def test_listing_users_rejects_invalid_or_group_entries(bad_users: list[str]) -> None:
    data = _load_contract_fact_sheet()
    data["listing_users"] = bad_users
    with pytest.raises(ValidationError):
        FactSheetSchema(**data)
