"""Automated evaluation regression test runner for Walter's checklist scenarios."""
import json
from pathlib import Path
import pytest
from sgb_contract_agent.rules.escalation_engine import evaluate_walter_escalation


def test_walter_eval_golden_rules():
    eval_file = Path(__file__).parent / "walter_scenarios.json"
    assert eval_file.exists(), f"Eval file not found at {eval_file}"

    with open(eval_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    cases = data.get("eval_cases", [])
    assert len(cases) >= 10, "Eval set must contain baseline plus 9 Walter scenarios"

    # Validate each Walter scenario case in the eval set
    for case in cases:
        eval_id = case.get("eval_id", "")
        if not eval_id.startswith("walter_scenario_"):
            continue

        item_nr = case.get("item_nr")
        if "sub_item_checks" in case:
            for sub_check in case["sub_item_checks"]:
                sub_nr = sub_check["item_nr"]
                facts = sub_check.get("facts", {})
                exp_status = sub_check["expected_status"]
                exp_role = sub_check["expected_approver_role"]

                status, role = evaluate_walter_escalation(sub_nr, facts)
                assert status == exp_status, f"[{eval_id} - {sub_nr}] Expected status {exp_status}, got {status}"
                assert role == exp_role, f"[{eval_id} - {sub_nr}] Expected role {exp_role}, got {role}"
        elif item_nr:
            facts = case.get("facts", {})
            exp_status = case["expected_status"]
            exp_role = case["expected_approver_role"]

            status, role = evaluate_walter_escalation(item_nr, facts)
            assert status == exp_status, f"[{eval_id}] Expected status {exp_status}, got {status}"
            assert role == exp_role, f"[{eval_id}] Expected role {exp_role}, got {role}"
