import pytest
from sgb_contract_agent.rules.escalation_engine import evaluate_walter_escalation

def test_item_1_1_2_liability_cap_defaults():
    # Compliant cap <= 100% is Sales Person per Walter
    status, role = evaluate_walter_escalation("1.1.2", {"capped": True, "cap_percent": 100})
    assert status == "GREEN"
    assert role == "Sales Person"
    
    # Cap > 100% escalates to BU Manager
    status, role = evaluate_walter_escalation("1.1.2", {"capped": True, "cap_percent": 200})
    assert status == "RED"
    assert role == "BU Manager"

    # Uncapped
    status, role = evaluate_walter_escalation("1.1.2", {"capped": False})
    assert status == "RED"
    assert role == "BU Manager"

def test_item_1_1_4_indemnity_defaults():
    # Capped indemnity is GREEN -> Sales Manager per Walter
    status, role = evaluate_walter_escalation("1.1.4", {"capped": True, "cap_percent": 100})
    assert status == "GREEN"
    assert role == "Sales Manager"

    # Uncapped indemnity is RED -> CEO Group per Walter
    status, role = evaluate_walter_escalation("1.1.4", {"capped": False})
    assert status == "RED"
    assert role == "CEO Group"

def test_item_1_1_6_sub_items():
    # 1.1.6.1 Warranty duration
    status, role = evaluate_walter_escalation("1.1.6.1", {"months": 48})
    assert status == "GREEN"
    assert role == "Sales Manager"

    status, role = evaluate_walter_escalation("1.1.6.1", {"months": 72})
    assert status == "RED"
    assert role == "General Manager"

    status, role = evaluate_walter_escalation("1.1.6.1", {"months": 96})
    assert status == "RED"
    assert role == "CEO Group"

    # 1.1.6.2 Clear start and end date
    status, role = evaluate_walter_escalation("1.1.6.2", {"clear_dates": True})
    assert status == "GREEN"
    assert role == "Sales Person"

    status, role = evaluate_walter_escalation("1.1.6.2", {"clear_dates": False})
    assert status == "RED"
    assert role == "Sales Manager"

def test_item_1_2_2_technical_complexity():
    # 1.2.2.1 High complexity
    status, role = evaluate_walter_escalation("1.2.2.1", {"complex": False})
    assert status == "GREEN"
    assert role == "Sales Person"

    status, role = evaluate_walter_escalation("1.2.2.1", {"complex": True})
    assert status == "RED"
    assert role == "BU Manager"

    # 1.2.2.2 Short circuit test (KS-Prüfung)
    status, role = evaluate_walter_escalation("1.2.2.2", {"short_circuit_test_required": False})
    assert status == "GREEN"
    assert role == "Sales Person"

    status, role = evaluate_walter_escalation("1.2.2.2", {"short_circuit_test_required": True})
    assert status == "RED"
    assert role == "CEO Group"

    # 1.2.2.3 Number of units requiring KS-Prüfung > 1
    status, role = evaluate_walter_escalation("1.2.2.3", {"ks_units": 1})
    assert status == "GREEN"
    assert role == "Sales Manager"

    status, role = evaluate_walter_escalation("1.2.2.3", {"ks_units": 3})
    assert status == "RED"
    assert role == "CEO Group"

def test_item_1_2_5_ebit_margin_over_20_percent():
    # Margin > 20% is GREEN -> Sales Person per Walter
    status, role = evaluate_walter_escalation("1.2.5", {"margin_percent": 22.5})
    assert status == "GREEN"
    assert role == "Sales Person"
    
    # Margin <= 20% is RED -> General Manager
    status, role = evaluate_walter_escalation("1.2.5", {"margin_percent": 18.0})
    assert status == "RED"
    assert role == "General Manager"

def test_item_1_2_9_storage_postponement():
    # 1.2.9.1 Order postponement duration
    status, role = evaluate_walter_escalation("1.2.9.1", {"postponement_months": 2})
    assert status == "GREEN"
    assert role == "Sales Manager"

    status, role = evaluate_walter_escalation("1.2.9.1", {"postponement_months": 5})
    assert status == "RED"
    assert role == "General Manager"

    # 1.2.9.2 Storage cost coverage
    status, role = evaluate_walter_escalation("1.2.9.2", {"cost_covered_by_client": True})
    assert status == "GREEN"
    assert role == "Sales Manager"

    status, role = evaluate_walter_escalation("1.2.9.2", {"cost_covered_by_client": False})
    assert status == "RED"
    assert role == "General Manager"

def test_item_1_2_13_bonding_no_bonds():
    # No bonds requested is GREEN -> Sales Person
    status, role = evaluate_walter_escalation("1.2.13", {"bonds_requested": False})
    assert status == "GREEN"
    assert role == "Sales Person"

    # Bonds requested within threshold
    status, role = evaluate_walter_escalation("1.2.13", {
        "bonds_requested": True,
        "performance_bond_percent": 10.0,
        "warranty_bond_percent": 5.0
    })
    assert status == "GREEN"
    assert role == "Sales Manager"

    # Performance bond > 10%
    status, role = evaluate_walter_escalation("1.2.13", {
        "bonds_requested": True,
        "performance_bond_percent": 15.0
    })
    assert status == "RED"
    assert role == "General Manager"

def test_item_1_2_14_frame_agreements():
    # Existing frame contract
    status, role = evaluate_walter_escalation("1.2.14", {"existing_frame_contract": True})
    assert status == "GREEN"
    assert role == "Sales Manager"

    # New frame contract
    status, role = evaluate_walter_escalation("1.2.14", {"new_frame_contract": True})
    assert status == "RED"
    assert role == "CEO Group"

    # No frame agreement
    status, role = evaluate_walter_escalation("1.2.14", {})
    assert status == "GREEN"
    assert role == "Sales Person"
