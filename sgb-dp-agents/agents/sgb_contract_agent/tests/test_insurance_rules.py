import pytest
from sgb_contract_agent.rules.insurance_rules import evaluate_insurance

def test_evaluate_insurance_within_limit():
    status, role, reasons = evaluate_insurance(
        contract_liabilities_eur=25_000_000,
        facts={"consequential_damages_excluded": True}
    )
    assert status == "GREEN"
    assert role == "Sales Person"
    assert len(reasons) == 0

def test_evaluate_insurance_exceeds_50m_limit():
    status, role, reasons = evaluate_insurance(
        contract_liabilities_eur=75_000_000,
        facts={"consequential_damages_excluded": True}
    )
    assert status == "RED"
    assert role == "General Manager"
    assert any("50m" in r.lower() or "50,000,000" in r.lower() or "limit" in r.lower() or "exceeding" in r.lower() for r in reasons)

def test_evaluate_insurance_offshore_referral():
    status, role, reasons = evaluate_insurance(
        contract_liabilities_eur=10_000_000,
        facts={"offshore_operations": True}
    )
    assert status == "RED"
    assert role == "CEO Group"
    assert any("offshore" in r.lower() for r in reasons)

def test_evaluate_insurance_waiver_of_subrogation():
    status, role, reasons = evaluate_insurance(
        contract_liabilities_eur=10_000_000,
        facts={"waiver_of_subrogation": True}
    )
    assert status == "RED"
    assert role == "General Manager"
    assert any("subrogation" in r.lower() or "regressverzicht" in r.lower() for r in reasons)
