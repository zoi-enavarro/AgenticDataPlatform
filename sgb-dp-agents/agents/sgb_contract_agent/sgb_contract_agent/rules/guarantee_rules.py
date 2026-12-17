"""SGB Group Treasury Guarantee Guideline rule evaluator."""
from pathlib import Path
from typing import Any
import yaml

_GUIDELINE_PATH = (
    Path(__file__).resolve().parents[1]
    / "knowledge"
    / "guidelines"
    / "group_guarantee_guideline.yaml"
)

def _load_guarantee_guideline() -> dict[str, Any]:
    if _GUIDELINE_PATH.exists():
        with open(_GUIDELINE_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}

def evaluate_guarantee(facts: dict[str, Any]) -> tuple[str, str, list[str]]:
    """Evaluates bank guarantees, bonds, and Konzernbürgschaften against Treasury guidelines.

    Returns:
        (status, approver_role, list_of_reasons)
        status: "GREEN" or "RED"
        approver_role: "Sales Person", "Sales Manager", "General Manager", or "Legal Check"
    """
    guideline = _load_guarantee_guideline()
    thresholds = guideline.get("bond_thresholds", {})
    perf_max = thresholds.get("performance_bond_max_percent", 10.0)
    warr_max = thresholds.get("warranty_bond_max_percent", 5.0)

    reasons: list[str] = []
    is_red = False
    required_role = "Sales Person"

    # 1. Check Parent Company Guarantee (Konzernbürgschaft)
    if facts.get("parent_company_guarantee_requested") or facts.get("konzernbuergschaft"):
        is_red = True
        required_role = "Legal Check"
        reasons.append("Parent Company Guarantee (Konzernbürgschaft) requested (requires Legal Check)")

    # 2. Check 4 Mandatory Bank Guarantee Elements
    missing_elements: list[str] = []
    if facts.get("scope_limited_to_contract") is False or facts.get("elem_a") is False:
        missing_elements.append("Obligations in line with main contract (elem_a)")
    if facts.get("max_liability_amount_fixed") is False or facts.get("elem_b") is False:
        missing_elements.append("Maximum liability amount (elem_b)")
    if facts.get("no_first_demand_obligation") is False or facts.get("elem_c") is False:
        missing_elements.append("Grace period for payment / No First-Demand obligation (elem_c)")
    if facts.get("fixed_expiry_date") is False or facts.get("elem_d") is False:
        missing_elements.append("Clear fixed expiry date (elem_d)")

    if missing_elements:
        is_red = True
        required_role = "Legal Check"
        reasons.append(f"Missing mandatory bank guarantee element(s): {', '.join(missing_elements)}")

    # 3. Check Bonds (Performance & Warranty Bonds)
    bonds_requested = facts.get("bonds_requested")
    perf_pct = facts.get("performance_bond_percent", 0.0)
    warr_pct = facts.get("warranty_bond_percent", 0.0)

    if bonds_requested or perf_pct > 0 or warr_pct > 0:
        if perf_pct > perf_max:
            is_red = True
            if required_role != "Legal Check":
                required_role = "General Manager"
            reasons.append(f"Performance bond {perf_pct}% exceeds standard threshold of {perf_max}%")
        
        if warr_pct > warr_max:
            is_red = True
            if required_role != "Legal Check":
                required_role = "General Manager"
            reasons.append(f"Warranty bond {warr_pct}% exceeds standard threshold of {warr_max}%")

        if not is_red:
            required_role = "Sales Manager"
    elif not is_red:
        required_role = "Sales Person"

    status = "RED" if is_red else "GREEN"
    return status, required_role, reasons


evaluate_guarantee_policy = evaluate_guarantee

