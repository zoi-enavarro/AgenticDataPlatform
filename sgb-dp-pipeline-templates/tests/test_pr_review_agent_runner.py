"""Test runner wrapper for agents/scripts/test_pr_review_agent.py in tests/ discovery."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "agents" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

_SPEC = importlib.util.spec_from_file_location(
    "_agents_scripts_test_pr_review_agent",
    SCRIPTS_DIR / "test_pr_review_agent.py",
)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

TestAdoPrClient = _MOD.TestAdoPrClient
TestComputeDeterministicVerdict = _MOD.TestComputeDeterministicVerdict
TestDiffNoiseFilteringAndTruncationGate = _MOD.TestDiffNoiseFilteringAndTruncationGate
TestEfficiencyTelemetryAndReleasePackaging = _MOD.TestEfficiencyTelemetryAndReleasePackaging
TestEscalationDiagnosticsAndReviewSummary = _MOD.TestEscalationDiagnosticsAndReviewSummary
TestExecuteAntigravityReview = _MOD.TestExecuteAntigravityReview
TestMakeGitTools = _MOD.TestMakeGitTools
TestPipelineStepTemplateAndRepoSkills = _MOD.TestPipelineStepTemplateAndRepoSkills
TestPreFlightShortCircuitsAndTwoPhasePipeline = _MOD.TestPreFlightShortCircuitsAndTwoPhasePipeline
TestResolveSkillDirAndEscalationReviewer = _MOD.TestResolveSkillDirAndEscalationReviewer
TestScrubAgentEnv = _MOD.TestScrubAgentEnv
TestSinglePassAndToolBudgetGuardrail = _MOD.TestSinglePassAndToolBudgetGuardrail
TestReviewModesAndTargetBranchPolicy = _MOD.TestReviewModesAndTargetBranchPolicy
TestDevelopMainPipelineYamlContracts = _MOD.TestDevelopMainPipelineYamlContracts

for _attr_name, _attr_val in vars(_MOD).items():
    if isinstance(_attr_val, type) and issubclass(_attr_val, unittest.TestCase) and _attr_val is not unittest.TestCase:
        globals()[_attr_name] = _attr_val

if __name__ == "__main__":
    unittest.main()
