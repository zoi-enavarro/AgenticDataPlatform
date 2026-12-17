from pathlib import Path
import pytest
import yaml

def test_insurance_manual_2026_yaml_structure():
    guideline_path = (
        Path(__file__).resolve().parents[1]
        / "sgb_contract_agent"
        / "knowledge"
        / "guidelines"
        / "insurance_manual_2026.yaml"
    )
    assert guideline_path.exists(), f"Missing {guideline_path}"
    with open(guideline_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    
    assert data["policy_name"] == "SGB-SMIT Group Insurance Manual 2026"
    assert "coverage_limits" in data
    assert data["coverage_limits"]["general_third_party_liability_eur"] >= 50_000_000
    assert "mandatory_referrals" in data
    assert any("environmental" in r.lower() for r in data["mandatory_referrals"])
    assert "consequential_damages_cap" in data


def test_group_guarantee_guideline_yaml_structure():
    guideline_path = (
        Path(__file__).resolve().parents[1]
        / "sgb_contract_agent"
        / "knowledge"
        / "guidelines"
        / "group_guarantee_guideline.yaml"
    )
    assert guideline_path.exists(), f"Missing {guideline_path}"
    with open(guideline_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    
    assert "bank_guarantee_mandatory_elements" in data
    elements = data["bank_guarantee_mandatory_elements"]
    assert len(elements) == 4
    assert any("expiry date" in str(e).lower() or "befristung" in str(e).lower() for e in elements)
    
    assert data["bond_thresholds"]["performance_bond_max_percent"] == 10.0
    assert data["bond_thresholds"]["warranty_bond_max_percent"] == 5.0
    assert data["konzernbuergschaft"]["mandatory_legal_check"] is True

