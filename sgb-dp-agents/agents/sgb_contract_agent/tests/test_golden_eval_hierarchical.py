"""Golden Eval Test Suite: Walter's Policy Engine & Hierarchical Checklist Requirements.

Verifies end-to-end:
- Insurance policy rules against Insurance Manual 2026.
- Bank guarantee & parent company bond rules against Group Guarantee Guideline.
- Walter's escalation overrides for 1.1.2, 1.1.4, 1.1.6 sub-items, 1.2.2 sub-items, 1.2.5, 1.2.9 sub-items, 1.2.11, 1.2.12, 1.2.13, 1.2.14.
- Hierarchical checklist parsing, rollup aggregation, and green role enforcement.
"""

from __future__ import annotations

import pytest
from sgb_contract_agent.rules.insurance_rules import evaluate_insurance
from sgb_contract_agent.rules.guarantee_rules import evaluate_guarantee
from sgb_contract_agent.rules.escalation_engine import evaluate_walter_escalation
from sgb_contract_agent.validation.checklist_parser import (
    get_parent_nr,
    parse_hierarchical_checklist,
    parse_checklist_nrs,
)
from sgb_contract_agent.validation.checklist_coverage import rollup_parent_rows
from sgb_contract_agent.validation.review_validator import (
    ReviewRow,
    validate_section_a_roles,
    validate_review_rows,
)


class TestInsuranceManual2026:
    """Verifies insurance policy rules against SGB Insurance Manual 2026."""

    def test_standard_liabilities_within_limit_pass(self):
        status, role, reasons = evaluate_insurance(10_000_000, {})
        assert status == "GREEN"
        assert role == "Sales Person"
        assert len(reasons) == 0

    def test_liabilities_exceeding_50m_limit_escalate_to_general_manager(self):
        status, role, reasons = evaluate_insurance(60_000_000, {})
        assert status == "RED"
        assert role == "General Manager"
        assert any("50,000,000 EUR" in r for r in reasons)

    def test_offshore_nuclear_aviation_escalate_to_ceo_group(self):
        for flag in ("offshore_operations", "nuclear_risk", "aviation_risk"):
            status, role, reasons = evaluate_insurance(5_000_000, {flag: True})
            assert status == "RED"
            assert role == "CEO Group"
            assert any("mandatory CEO referral" in r for r in reasons)

    def test_uncapped_liability_escalates_to_ceo_group(self):
        status, role, reasons = evaluate_insurance(5_000_000, {"uncapped_liability": True})
        assert status == "RED"
        assert role == "CEO Group"
        assert any("Uncapped overall contract liability" in r for r in reasons)

    def test_waiver_of_subrogation_escalates_to_general_manager(self):
        status, role, reasons = evaluate_insurance(5_000_000, {"waiver_of_subrogation": True})
        assert status == "RED"
        assert role == "General Manager"

    def test_environmental_and_direct_claims_escalate_to_general_manager(self):
        status, role, _ = evaluate_insurance(5_000_000, {"environmental_non_standard": True})
        assert status == "RED"
        assert role == "General Manager"

        status, role, _ = evaluate_insurance(5_000_000, {"direct_claim_clause": True})
        assert status == "RED"
        assert role == "General Manager"

    def test_consequential_damages_uncovered_escalates_to_general_manager(self):
        status, role, reasons = evaluate_insurance(
            5_000_000,
            {"consequential_damages_excluded": False, "consequential_damages_capped": False},
        )
        assert status == "RED"
        assert role == "General Manager"
        assert any("Consequential damages neither excluded nor capped" in r for r in reasons)


class TestGroupGuaranteeGuideline:
    """Verifies guarantee and bond rules against Group Treasury Guarantee Guideline."""

    def test_parent_company_guarantee_requires_legal_check(self):
        status, role, reasons = evaluate_guarantee({"parent_company_guarantee_requested": True})
        assert status == "RED"
        assert role == "Legal Check"
        assert any("Parent Company Guarantee" in r for r in reasons)

        status, role, reasons = evaluate_guarantee({"konzernbuergschaft": True})
        assert status == "RED"
        assert role == "Legal Check"

    def test_missing_mandatory_bank_guarantee_elements_require_legal_check(self):
        status, role, reasons = evaluate_guarantee({"elem_a": False})
        assert status == "RED"
        assert role == "Legal Check"
        assert any("Missing mandatory bank guarantee element" in r for r in reasons)

    def test_performance_bond_over_10_percent_escalates_to_general_manager(self):
        status, role, reasons = evaluate_guarantee({"performance_bond_percent": 15.0})
        assert status == "RED"
        assert role == "General Manager"
        assert any("Performance bond" in r for r in reasons)

    def test_warranty_bond_over_5_percent_escalates_to_general_manager(self):
        status, role, reasons = evaluate_guarantee({"warranty_bond_percent": 8.0})
        assert status == "RED"
        assert role == "General Manager"
        assert any("Warranty bond" in r for r in reasons)

    def test_bonds_within_thresholds_pass_with_sales_manager(self):
        status, role, reasons = evaluate_guarantee({
            "bonds_requested": True,
            "performance_bond_percent": 10.0,
            "warranty_bond_percent": 5.0,
        })
        assert status == "GREEN"
        assert role == "Sales Manager"
        assert len(reasons) == 0

    def test_no_bonds_pass_with_sales_person(self):
        status, role, reasons = evaluate_guarantee({"bonds_requested": False})
        assert status == "GREEN"
        assert role == "Sales Person"
        assert len(reasons) == 0


class TestWalterEscalationOverrides:
    """Verifies Walter's decision rules for specific checklist item numbers."""

    def test_1_1_2_limitation_of_liability(self):
        status, role = evaluate_walter_escalation("1.1.2", {"capped": True, "cap_percent": 100})
        assert (status, role) == ("GREEN", "Sales Person")

        status, role = evaluate_walter_escalation("1.1.2", {"capped": True, "cap_percent": 150})
        assert (status, role) == ("RED", "BU Manager")

        status, role = evaluate_walter_escalation("1.1.2", {"capped": False})
        assert (status, role) == ("RED", "BU Manager")

    def test_1_1_4_indemnity(self):
        status, role = evaluate_walter_escalation("1.1.4", {"capped": True})
        assert (status, role) == ("GREEN", "Sales Manager")

        status, role = evaluate_walter_escalation("1.1.4", {"capped": False})
        assert (status, role) == ("RED", "CEO Group")

    def test_1_1_6_warranty_sub_items(self):
        # 1.1.6.1: duration
        assert evaluate_walter_escalation("1.1.6.1", {"months": 48}) == ("GREEN", "Sales Manager")
        assert evaluate_walter_escalation("1.1.6.1", {"months": 72}) == ("RED", "General Manager")
        assert evaluate_walter_escalation("1.1.6.1", {"months": 96}) == ("RED", "CEO Group")

        # 1.1.6.2: clear dates
        assert evaluate_walter_escalation("1.1.6.2", {"clear_dates": True}) == ("GREEN", "Sales Person")
        assert evaluate_walter_escalation("1.1.6.2", {"clear_dates": False}) == ("RED", "Sales Manager")

        # 1.1.6.3: earlier start
        assert evaluate_walter_escalation("1.1.6.3", {"earlier_start": False}) == ("GREEN", "Sales Person")
        assert evaluate_walter_escalation("1.1.6.3", {"earlier_start": True}) == ("RED", "Sales Manager")

        # 1.1.6.4: full warranty restart
        assert evaluate_walter_escalation("1.1.6.4", {"full_warranty_restart": False}) == ("GREEN", "Sales Person")
        assert evaluate_walter_escalation("1.1.6.4", {"full_warranty_restart": True}) == ("RED", "Sales Manager")

        # 1.1.6.5: in/out costs excluded
        assert evaluate_walter_escalation("1.1.6.5", {"in_out_costs_excluded": True}) == ("GREEN", "Sales Manager")
        assert evaluate_walter_escalation("1.1.6.5", {"in_out_costs_excluded": False}) == ("RED", "General Manager")

        # 1.1.6.6: cost ceiling exists
        assert evaluate_walter_escalation("1.1.6.6", {"cost_ceiling_exists": True}) == ("GREEN", "Sales Manager")
        assert evaluate_walter_escalation("1.1.6.6", {"cost_ceiling_exists": False}) == ("RED", "General Manager")

        # 1.1.6.7 & 1.1.6.8: availability guarantee
        assert evaluate_walter_escalation("1.1.6.7", {}) == ("GREEN", "Sales Person")
        assert evaluate_walter_escalation("1.1.6.8", {"availability_guarantee": False}) == ("GREEN", "Sales Person")
        assert evaluate_walter_escalation("1.1.6.8", {"availability_guarantee": True}) == ("RED", "General Manager")

    def test_1_2_2_technical_complexity(self):
        # 1.2.2.1
        assert evaluate_walter_escalation("1.2.2.1", {"complex": False}) == ("GREEN", "Sales Person")
        assert evaluate_walter_escalation("1.2.2.1", {"complex": True}) == ("RED", "BU Manager")

        # 1.2.2.2 short circuit test
        assert evaluate_walter_escalation("1.2.2.2", {"short_circuit_test_required": False}) == ("GREEN", "Sales Person")
        assert evaluate_walter_escalation("1.2.2.2", {"short_circuit_test_required": True}) == ("RED", "CEO Group")

        # 1.2.2.3 units requiring KS test
        assert evaluate_walter_escalation("1.2.2.3", {"ks_units": 1}) == ("GREEN", "Sales Manager")
        assert evaluate_walter_escalation("1.2.2.3", {"ks_units": 2}) == ("RED", "CEO Group")

        # 1.2.2.4 seismic stress
        assert evaluate_walter_escalation("1.2.2.4", {"seismic_stress": False}) == ("GREEN", "Sales Person")
        assert evaluate_walter_escalation("1.2.2.4", {"seismic_stress": True}) == ("RED", "General Manager")

    def test_1_2_5_ebit_margin(self):
        assert evaluate_walter_escalation("1.2.5", {"margin_percent": 22.0}) == ("GREEN", "Sales Person")
        assert evaluate_walter_escalation("1.2.5", {"margin_percent": 15.0}) == ("RED", "General Manager")

    def test_1_2_9_storage_and_postponement(self):
        assert evaluate_walter_escalation("1.2.9.1", {"postponement_months": 2}) == ("GREEN", "Sales Manager")
        assert evaluate_walter_escalation("1.2.9.1", {"postponement_months": 3}) == ("RED", "General Manager")

        assert evaluate_walter_escalation("1.2.9.2", {"cost_covered_by_client": True}) == ("GREEN", "Sales Manager")
        assert evaluate_walter_escalation("1.2.9.2", {"cost_covered_by_client": False}) == ("RED", "General Manager")

    def test_1_2_11_and_12_konzernbuergschaft(self):
        assert evaluate_walter_escalation("1.2.11", {"konzernbuergschaft": True}) == ("RED", "Legal Check")
        assert evaluate_walter_escalation("1.2.12", {"konzernbuergschaft": True}) == ("RED", "Legal Check")

    def test_1_2_13_bonding(self):
        assert evaluate_walter_escalation("1.2.13", {"bonds_requested": False}) == ("GREEN", "Sales Person")
        assert evaluate_walter_escalation("1.2.13", {"bonds_requested": True, "performance_bond_percent": 15.0}) == ("RED", "General Manager")

    def test_1_2_14_frame_agreements(self):
        assert evaluate_walter_escalation("1.2.14", {"existing_frame_contract": True}) == ("GREEN", "Sales Manager")
        assert evaluate_walter_escalation("1.2.14", {"new_frame_contract": True}) == ("RED", "CEO Group")
        assert evaluate_walter_escalation("1.2.14", {}) == ("GREEN", "Sales Person")


class TestHierarchicalChecklistAndRollup:
    """Verifies hierarchical parsing and rollup aggregation rules."""

    def test_parent_nr_resolution(self):
        assert get_parent_nr("1.1.6.1") == "1.1.6"
        assert get_parent_nr("1.2.2.2") == "1.2.2"
        assert get_parent_nr("1.2.9.1") == "1.2.9"
        assert get_parent_nr("1.1.6") is None
        assert get_parent_nr("1.1") is None

    def test_parse_hierarchical_checklist_groups_sub_items(self):
        md = """
| Nr. | Frage |
| :--- | :--- |
| **1.1.6** | Gewährleistung |
| **1.1.6.1** | Gewährleistungsdauer |
| **1.1.6.2** | Klares Start- und Enddatum |
| **1.2.1** | Preise |
"""
        grouped = parse_hierarchical_checklist(md)
        assert grouped["1.1.6"] == ["1.1.6.1", "1.1.6.2"]
        assert grouped["1.2.1"] == []

    def test_rollup_parent_rows_aggregates_red_and_highest_approver(self):
        child_rows = [
            {"nr": "1.1.6.1", "status": "green", "freigabe": "Sales Manager"},
            {"nr": "1.1.6.2", "status": "red", "freigabe": "General Manager"},
            {"nr": "1.1.6.3", "status": "red", "freigabe": "CEO Group"},
        ]
        rolled = rollup_parent_rows(child_rows)
        parent = next((r for r in rolled if r["nr"] == "1.1.6"), None)
        assert parent is not None
        assert parent["status"] == "red"
        assert parent["freigabe"] == "CEO Group"


class TestGreenRoleEnforcementAndValidation:
    """Verifies green role enforcement and Section A/B row validation invariants."""

    def test_green_rows_require_responsible_role(self):
        tbl_valid = """
| Nr. | Frage | Status | Verantwortlicher |
| :--- | :--- | :--- | :--- |
| 1.1 | Liability | 🟢 | Sales Person |
"""
        errors = validate_section_a_roles(tbl_valid)
        assert len(errors) == 0

        tbl_missing_role = """
| Nr. | Frage | Status | Verantwortlicher |
| :--- | :--- | :--- | :--- |
| 1.1 | Liability | 🟢 | — |
"""
        errors = validate_section_a_roles(tbl_missing_role)
        assert len(errors) == 1
        assert "Missing responsible role" in errors[0]

    def test_validate_review_rows_invariants(self):
        # Green row without role fails
        row_green_norole = ReviewRow(nr="1.1", status="green", freigabe="")
        res = validate_review_rows([row_green_norole])
        assert not res.ok
        assert any(i.code == "RESPONSIBLE_ROLE_MISSING" for i in res.issues)

        # Red row without approver fails
        row_red_noapprover = ReviewRow(nr="1.1", status="red", freigabe="")
        res = validate_review_rows([row_red_noapprover])
        assert not res.ok
        assert any(i.code == "APPROVAL_MISSING" for i in res.issues)

        # Type A missing clause marked RED fails
        row_type_a = ReviewRow(nr="1.1", status="red", fundstelle="clause not found", condition_type="A", freigabe="BU Manager")
        res = validate_review_rows([row_type_a])
        assert not res.ok
        assert any(i.code == "TYPE_A_NOT_FOUND_RED" for i in res.issues)

        # Type B missing clause marked GREEN fails
        row_type_b = ReviewRow(nr="1.2", status="green", fundstelle="clause not found", condition_type="B", freigabe="Sales Person")
        res = validate_review_rows([row_type_b])
        assert not res.ok
        assert any(i.code == "TYPE_B_NOT_FOUND_GREEN" for i in res.issues)
