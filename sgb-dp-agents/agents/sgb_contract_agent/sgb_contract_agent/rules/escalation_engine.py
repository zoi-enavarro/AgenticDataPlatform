"""Deterministic Escalation & Decision Rules Engine in Python.

Encodes Walter's escalation overrides and approval matrix across Section 1.1 and 1.2
checklist items (1.1.2, 1.1.4, 1.1.6 sub-items, 1.2.2 sub-items, 1.2.5, 1.2.9 sub-items,
1.2.11, 1.2.12, 1.2.13, 1.2.14).
"""
from typing import Any
from .guarantee_rules import evaluate_guarantee

def evaluate_walter_escalation(item_nr: str, facts: dict[str, Any]) -> tuple[str, str]:
    """Evaluates a checklist item number against Walter's decision rules.

    Args:
        item_nr: Standard checklist item ID (e.g. '1.1.2', '1.1.6.1', '1.2.5', '1.2.13')
        facts: Extracted contract terms and risk flags

    Returns:
        (status, approver_role)
        status: "GREEN" or "RED"
        approver_role: "Sales Person", "Sales Manager", "BU Manager", "General Manager", "CEO Group", "Legal Check"
    """
    item = item_nr.strip()

    # --- 1.1.2 Limitation of Liability ---
    if item == "1.1.2":
        capped = facts.get("capped", True)
        cap_percent = facts.get("cap_percent")
        if not capped:
            return "RED", "BU Manager"
        if cap_percent is not None and cap_percent > 100:
            return "RED", "BU Manager"
        return "GREEN", "Sales Person"

    # --- 1.1.4 Indemnity ---
    if item == "1.1.4":
        capped = facts.get("capped", True)
        if not capped:
            return "RED", "CEO Group"
        return "GREEN", "Sales Manager"

    # --- 1.1.6 Warranty Sub-items ---
    if item == "1.1.6.1":
        months = facts.get("months", facts.get("warranty_months", 48))
        if months <= 60:
            return "GREEN", "Sales Manager"
        elif months <= 84:
            return "RED", "General Manager"
        else:
            return "RED", "CEO Group"

    if item == "1.1.6.2":
        clear_dates = facts.get("clear_dates", facts.get("has_clear_dates", True))
        if clear_dates:
            return "GREEN", "Sales Person"
        return "RED", "Sales Manager"

    if item == "1.1.6.3":
        earlier_start = facts.get("earlier_start", False)
        if earlier_start:
            return "RED", "Sales Manager"
        return "GREEN", "Sales Person"

    if item == "1.1.6.4":
        full_restart = facts.get("full_warranty_restart", False)
        if full_restart:
            return "RED", "Sales Manager"
        return "GREEN", "Sales Person"

    if item == "1.1.6.5":
        excluded = facts.get("in_out_costs_excluded", facts.get("in_out_costs_capped", True))
        if excluded:
            return "GREEN", "Sales Manager"
        return "RED", "General Manager"

    if item == "1.1.6.6":
        ceiling = facts.get("cost_ceiling_exists", True)
        if ceiling:
            return "GREEN", "Sales Manager"
        return "RED", "General Manager"

    if item in ("1.1.6.7", "1.1.6.8"):
        if item == "1.1.6.8" and facts.get("availability_guarantee", False):
            return "RED", "General Manager"
        return "GREEN", "Sales Person"

    if item == "1.1.6":
        return "GREEN", "Sales Manager"

    # --- 1.2.2 Technical Complexity Sub-items ---
    if item == "1.2.2.1":
        is_complex = facts.get("complex", facts.get("high_complexity", False))
        if is_complex:
            return "RED", "BU Manager"
        return "GREEN", "Sales Person"

    if item == "1.2.2.2":
        ks_req = facts.get("short_circuit_test_required", facts.get("ks_required", False))
        if ks_req:
            return "RED", "CEO Group"
        return "GREEN", "Sales Person"

    if item == "1.2.2.3":
        ks_units = facts.get("ks_units", facts.get("units", 1))
        if ks_units > 1:
            return "RED", "CEO Group"
        return "GREEN", "Sales Manager"

    if item == "1.2.2.4":
        seismic = facts.get("seismic_stress", False)
        if seismic:
            return "RED", "General Manager"
        return "GREEN", "Sales Person"

    if item == "1.2.2":
        if facts.get("short_circuit_test_required") or facts.get("ks_required"):
            return "RED", "CEO Group"
        return "GREEN", "Sales Person"

    # --- 1.2.5 EBIT Margin ---
    if item == "1.2.5":
        margin = facts.get("margin_percent", 25.0)
        if margin > 20.0:
            return "GREEN", "Sales Person"
        return "RED", "General Manager"

    # --- 1.2.9 Storage & Postponement ---
    if item == "1.2.9.1":
        duration = facts.get("postponement_months", facts.get("months", 0))
        if duration <= 2:
            return "GREEN", "Sales Manager"
        return "RED", "General Manager"

    if item == "1.2.9.2":
        cost_covered = facts.get("cost_covered_by_client", facts.get("cost_covered", True))
        if cost_covered:
            return "GREEN", "Sales Manager"
        return "RED", "General Manager"

    if item == "1.2.9":
        duration = facts.get("postponement_months", facts.get("months", 0))
        cost_covered = facts.get("cost_covered_by_client", facts.get("cost_covered", True))
        if duration == 0:
            return "GREEN", "Sales Person"
        if duration <= 2 and cost_covered:
            return "GREEN", "Sales Manager"
        return "RED", "General Manager"

    # --- 1.2.11 & 1.2.12 Securities & Guarantees ---
    if item in ("1.2.11", "1.2.12"):
        status, role, _ = evaluate_guarantee(facts)
        return status, role

    # --- 1.2.13 Bonding ---
    if item == "1.2.13":
        bonds_requested = facts.get("bonds_requested", False)
        perf_pct = facts.get("performance_bond_percent", 0.0)
        warr_pct = facts.get("warranty_bond_percent", 0.0)
        if not bonds_requested and perf_pct == 0 and warr_pct == 0:
            return "GREEN", "Sales Person"
        if perf_pct > 10.0 or warr_pct > 5.0:
            return "RED", "General Manager"
        return "GREEN", "Sales Manager"

    # --- 1.2.14 Frame Agreements ---
    if item == "1.2.14":
        if facts.get("new_frame_contract") or facts.get("new_frame"):
            return "RED", "CEO Group"
        if facts.get("existing_frame_contract") or facts.get("existing_frame"):
            return "GREEN", "Sales Manager"
        return "GREEN", "Sales Person"

    # Default fallback
    return "GREEN", "Sales Person"
