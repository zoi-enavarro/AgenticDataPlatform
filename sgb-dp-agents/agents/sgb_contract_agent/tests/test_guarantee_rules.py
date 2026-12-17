import pytest
from sgb_contract_agent.rules.guarantee_rules import evaluate_guarantee

def test_evaluate_guarantee_compliant_bank_guarantee():
    facts = {
        "scope_limited_to_contract": True,
        "max_liability_amount_fixed": True,
        "no_first_demand_obligation": True,
        "fixed_expiry_date": True,
        "parent_company_guarantee_requested": False,
        "bonds_requested": True,
        "performance_bond_percent": 10.0,
        "warranty_bond_percent": 5.0,
    }
    status, role, reasons = evaluate_guarantee(facts)
    assert status == "GREEN"
    assert role == "Sales Manager"
    assert len(reasons) == 0

def test_evaluate_guarantee_no_bonds():
    facts = {
        "scope_limited_to_contract": True,
        "max_liability_amount_fixed": True,
        "no_first_demand_obligation": True,
        "fixed_expiry_date": True,
        "bonds_requested": False,
    }
    status, role, reasons = evaluate_guarantee(facts)
    assert status == "GREEN"
    assert role == "Sales Person"
    assert len(reasons) == 0

def test_evaluate_guarantee_missing_mandatory_element():
    facts = {
        "scope_limited_to_contract": True,
        "max_liability_amount_fixed": True,
        "no_first_demand_obligation": False,  # Missing No First-Demand
        "fixed_expiry_date": True,
    }
    status, role, reasons = evaluate_guarantee(facts)
    assert status == "RED"
    assert role == "Legal Check"
    assert any("grace period" in r.lower() or "first-demand" in r.lower() or "elem_c" in r.lower() for r in reasons)

def test_evaluate_guarantee_parent_company_guarantee():
    facts = {
        "parent_company_guarantee_requested": True,
    }
    status, role, reasons = evaluate_guarantee(facts)
    assert status == "RED"
    assert role == "Legal Check"
    assert any("parent company guarantee" in r.lower() or "konzernbürgschaft" in r.lower() for r in reasons)

def test_evaluate_guarantee_bond_exceeding_threshold():
    facts = {
        "scope_limited_to_contract": True,
        "max_liability_amount_fixed": True,
        "no_first_demand_obligation": True,
        "fixed_expiry_date": True,
        "bonds_requested": True,
        "performance_bond_percent": 15.0,  # Exceeds 10%
    }
    status, role, reasons = evaluate_guarantee(facts)
    assert status == "RED"
    assert role == "General Manager"
    assert any("performance bond" in r.lower() for r in reasons)
