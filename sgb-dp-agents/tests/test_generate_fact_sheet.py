from pathlib import Path

import docx
import yaml

from scripts.generate_fact_sheet import (
    LABELS,
    FactSheetSchema,
    generate_fact_sheet,
    validate_no_emojis,
)


def _extract_all_text_from_docx(docx_path: Path) -> str:
    """Extract all text from paragraphs and tables in a docx document."""
    doc = docx.Document(str(docx_path))
    parts: list[str] = []
    for p in doc.paragraphs:
        if p.text:
            parts.append(p.text)
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if p.text:
                        parts.append(p.text)
    return "\n".join(parts)


def test_labels_structure_and_symmetry():
    """Verify that LABELS has complete symmetry between en and de keys."""
    assert "en" in LABELS
    assert "de" in LABELS
    assert set(LABELS["en"].keys()) == set(LABELS["de"].keys())

    for key, val_en in LABELS["en"].items():
        val_de = LABELS["de"][key]
        if isinstance(val_en, list):
            assert isinstance(val_de, list)
            assert len(val_en) == len(val_de)
        else:
            assert isinstance(val_de, str)


def test_contract_agent_fact_sheet_de_yaml_validity():
    """Verify sgb_contract_agent/fact_sheet.de.yaml against schema and corporate rules."""
    de_yaml_path = Path("agents/sgb_contract_agent/fact_sheet.de.yaml")
    assert de_yaml_path.exists(), "fact_sheet.de.yaml must exist for sgb_contract_agent"

    with open(de_yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    # 1. Zero emojis
    validate_no_emojis(data)

    # 2. Strict Pydantic schema validation
    schema_obj = FactSheetSchema(**data)
    assert schema_obj.agent_name == "sgb_contract_agent"
    assert schema_obj.readiness_status == "Pilot"
    assert schema_obj.header.version == "2.1.0"
    assert schema_obj.section_5_governance.business_owner.name == "Bernhard Kühn"
    assert "extern.daniel.rauser@sgb-smit.group" in schema_obj.section_5_governance.platform_custodian.email


def test_fact_sheet_generation_english(tmp_path):
    """Verify that lang='en' generates expected English labels."""
    agent_dir = Path("agents/sgb_contract_agent")
    out_docx = tmp_path / "fact_sheet_en.docx"

    success = generate_fact_sheet(agent_dir, out_docx, lang="en")
    assert success is True
    assert out_docx.exists()

    text = _extract_all_text_from_docx(out_docx)

    # English labels should be present
    assert "Problem Statement:" in text
    assert "Business Solution:" in text
    assert "Target Personas:" in text
    assert "HUMAN-IN-THE-LOOP GUARANTEE" in text
    assert "Step 1" in text
    assert "Direct Access URL" in text
    assert "IT Support Channel" in text
    assert "Version:" in text
    assert "Date:" in text


def test_fact_sheet_generation_german(tmp_path):
    """Verify that lang='de' renders German UI strings and no leftover English UI labels."""
    agent_dir = Path("agents/sgb_contract_agent")
    out_docx = tmp_path / "fact_sheet_de.docx"

    success = generate_fact_sheet(agent_dir, out_docx, lang="de")
    assert success is True
    assert out_docx.exists()

    text = _extract_all_text_from_docx(out_docx)

    # German UI labels must be present
    assert "Problemstellung:" in text
    assert "Lösung:" in text
    assert "Zielgruppen:" in text
    assert "HUMAN-IN-THE-LOOP-GARANTIE" in text
    assert "Schritt 1" in text
    assert "Direkter Zugangslink" in text
    assert "IT-Support-Kanal" in text
    assert "STATUS: PILOT" in text
    assert "ZUGANG: ENTRA ID SSO" in text
    assert "Datum:" in text
    assert "Bernhard Kühn" in text

    # Strict check: Zero leftover hardcoded English UI labels
    forbidden_english_ui_labels = [
        "Problem Statement:",
        "Business Solution:",
        "Target Personas:",
        "HUMAN-IN-THE-LOOP GUARANTEE",
        "Step 1",
        "Step 2",
        "Step 3",
        "Step 4",
        "Direct Access URL",
        "IT Support Channel",
        "Date:",
        "ACCESS: ENTRA ID SSO",
    ]
    for lbl in forbidden_english_ui_labels:
        assert lbl not in text, f"Found leftover English UI label '{lbl}' in German fact sheet"


def test_fact_sheet_fallback_to_english_yaml_with_german_ui(tmp_path, capsys):
    """Verify that an agent without fact_sheet.de.yaml logs a warning and falls back to fact_sheet.yaml using German UI."""
    agent_dir = Path("agents/agent_health_agent")
    out_docx = tmp_path / "agent_health_de.docx"

    # agent_health_agent does not have fact_sheet.de.yaml
    assert not (agent_dir / "fact_sheet.de.yaml").exists()

    success = generate_fact_sheet(agent_dir, out_docx, lang="de")
    assert success is True
    assert out_docx.exists()

    captured = capsys.readouterr()
    assert "Warning: fact_sheet.de.yaml not found for agent_health_agent" in captured.out

    text = _extract_all_text_from_docx(out_docx)
    # German UI labels are applied even when content is from English yaml
    assert "Problemstellung:" in text
    assert "Lösung:" in text
    assert "Schritt 1" in text
    assert "HUMAN-IN-THE-LOOP-GARANTIE" in text
