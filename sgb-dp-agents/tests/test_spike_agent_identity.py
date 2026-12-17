"""Unit tests for scripts/spike_agent_identity.py helper functions (T32 / #55095)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from scripts import spike_agent_identity


class TestSpikeAgentIdentityHelpers(unittest.TestCase):
    def test_engine_principal_uses_real_org_identity_pool(self) -> None:
        principal = spike_agent_identity.engine_principal(
            org_id="800773337081",
            project_number="203848094741",
            region="europe-west1",
            engine_id="6302809668737564672",
        )
        self.assertEqual(
            principal,
            "principal://agents.global.org-800773337081.system.id.goog/resources/aiplatform/"
            "projects/203848094741/locations/europe-west1/reasoningEngines/6302809668737564672",
        )

    def test_summarize_probe_captures_live_status_and_error(self) -> None:
        summary = spike_agent_identity.summarize_probe(
            mode="agent_identity",
            target="gs://agents-legal_agent-output/spike-t32/probe.txt",
            ok=True,
            principal="principal://agents.global.org-800773337081.system.id.goog/...",
            detail="HTTP 200 object created (generation=1729330000)",
        )
        self.assertEqual(summary["mode"], "agent_identity")
        self.assertTrue(summary["ok"])
        self.assertIn("generation=", summary["detail"])

    def test_parse_effective_identity_from_spec(self) -> None:
        data = {
            "name": "projects/203848094741/locations/europe-west1/reasoningEngines/6784369373424386048",
            "spec": {
                "effectiveIdentity": (
                    "agents.global.org-800773337081.system.id.goog/resources/aiplatform/"
                    "projects/203848094741/locations/europe-west1/reasoningEngines/6784369373424386048"
                )
            },
        }
        identity = spike_agent_identity.parse_effective_identity(data)
        self.assertTrue(identity.startswith("principal://"))
        self.assertIn("6784369373424386048", identity)

    def test_detect_mtls_requirement(self) -> None:
        env_vars_with_fix = [
            {"name": "GOOGLE_API_USE_MTLS_ENDPOINT", "value": "never"},
            {"name": "GOOGLE_API_USE_CLIENT_CERTIFICATE", "value": "false"},
        ]
        self.assertFalse(spike_agent_identity.has_mtls_hazard(env_vars_with_fix))

        env_vars_without_fix = [
            {"name": "GOOGLE_CLOUD_LOCATION", "value": "eu"},
        ]
        self.assertTrue(spike_agent_identity.has_mtls_hazard(env_vars_without_fix))

    @patch("scripts.spike_agent_identity.run_mock_probes")
    def test_run_probes_mock_fallback(self, mock_probes: MagicMock) -> None:
        mock_probes.return_value = {
            "probe_a1_gcs_agent_identity": {"ok": True},
            "probe_a2_rag_agent_identity": {"ok": True},
            "probe_b_gcs_user_delegated": {"ok": True},
        }
        results = spike_agent_identity.run_all_probes(mock=True)
        self.assertIn("probe_a1_gcs_agent_identity", results)
        self.assertTrue(results["probe_a1_gcs_agent_identity"]["ok"])


if __name__ == "__main__":
    unittest.main()
