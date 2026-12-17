"""SGB Insurance Manual 2026 rule evaluator."""
from pathlib import Path
from typing import Any
import yaml

_GUIDELINE_PATH = (
    Path(__file__).resolve().parents[1]
    / "knowledge"
    / "guidelines"
    / "insurance_manual_2026.yaml"
)

def _load_insurance_guideline() -> dict[str, Any]:
    if _GUIDELINE_PATH.exists():
        with open(_GUIDELINE_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}

def evaluate_insurance(contract_liabilities_eur: float, facts: dict[str, Any]) -> tuple[str, str, list[str]]:
    """Evaluates contract liabilities and facts against Insurance Manual 2026.

    Returns:
        (status, approver_role, list_of_reasons)
        status: "GREEN" or "RED"
        approver_role: "Sales Person", "Sales Manager", "General Manager", or "CEO Group"
    """
    guideline = _load_insurance_guideline()
    limits = guideline.get("coverage_limits", {})
    general_limit = limits.get("general_third_party_liability_eur", 50_000_000)

    reasons: list[str] = []
    required_role = "Sales Person"
    is_red = False

    # 1. Check monetary coverage limit
    if contract_liabilities_eur > general_limit:
        is_red = True
        required_role = "General Manager"
        reasons.append(
            f"Contractual liabilities ({contract_liabilities_eur:,.0f} EUR) exceed "
            f"general third party liability limit of {general_limit:,.0f} EUR"
        )

    # 2. Check mandatory referrals and risk flags
    if facts.get("offshore_operations") or facts.get("nuclear_risk") or facts.get("aviation_risk"):
        is_red = True
        required_role = "CEO Group"
        reasons.append("Offshore wind, nuclear, or aviation exposure risks (mandatory CEO referral)")

    if facts.get("uncapped_liability"):
        is_red = True
        required_role = "CEO Group"
        reasons.append("Uncapped overall contract liability (mandatory CEO referral)")

    if facts.get("waiver_of_subrogation"):
        is_red = True
        if required_role != "CEO Group":
            required_role = "General Manager"
        reasons.append("Waiver of subrogation (Regressverzicht) against third parties")

    if facts.get("environmental_non_standard") or facts.get("uncapped_pollution"):
        is_red = True
        if required_role != "CEO Group":
            required_role = "General Manager"
        reasons.append("Non-standard environmental impairment clauses or uncapped pollution liability")

    if facts.get("direct_claim_clause"):
        is_red = True
        if required_role != "CEO Group":
            required_role = "General Manager"
        reasons.append("Direct claims / cut-through clauses by client to SGB primary insurer")

    # 3. Consequential damages
    if facts.get("consequential_damages_excluded") is False and facts.get("consequential_damages_capped") is False:
        is_red = True
        if required_role not in ("General Manager", "CEO Group"):
            required_role = "General Manager"
        reasons.append("Consequential damages neither excluded nor capped")

    status = "RED" if is_red else "GREEN"
    return status, required_role, reasons


evaluate_insurance_policy = evaluate_insurance

