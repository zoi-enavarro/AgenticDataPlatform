"""Agent Registry entry builder and the verify path (API mocked)."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents" / "scripts"))
import agent_deploy  # noqa: E402

MANIFEST = {
    "description": "d",
    "version": "1",
    "tools": {"mcp": [{"name": "docx_mcp", "env_var": "DOCX_MCP_URL"}], "apis": [{"name": "some_api"}]},
}
CFG = {"region": "europe-west1", "engine": "42"}


class TestEntryBuilder(unittest.TestCase):
    def build(self, env_vars: dict) -> list[dict]:
        with tempfile.TemporaryDirectory() as tmp, patch.object(agent_deploy, "AGENTS_DIR", Path(tmp)), \
                patch.object(agent_deploy, "_agent_env_vars", return_value=env_vars):
            (Path(tmp) / "my_agent").mkdir()
            return agent_deploy._agent_registry_services_for_manifest("my_agent", MANIFEST, "dev", "live", CFG)

    def test_tool_url_comes_from_the_env_file_and_tool_entries_are_not_created(self) -> None:
        entries = {e["service_id"]: e for e in self.build({"DOCX_MCP_URL": "https://mcp.example/x"})}
        tool = entries["catalog-my-agent-docx-mcp"]
        self.assertEqual(tool["payload"]["interfaces"][0]["url"], "https://mcp.example/x")
        self.assertEqual(tool["payload"]["displayName"], "catalog-my-agent-docx-mcp")
        self.assertLessEqual(len(tool["payload"]["displayName"]), 63)
        self.assertIs(tool["create_if_missing"], False)
        self.assertNotIn("catalog-my-agent-some-api", entries)

    def test_no_entry_is_built_without_a_real_url(self) -> None:
        ids = [e["service_id"] for e in self.build({})]
        self.assertEqual(ids, ["my-agent-live", "catalog-my-agent-live"])
        self.assertNotIn("placeholder.invalid", repr(self.build({})))


class TestFindInAgentRegistry(unittest.TestCase):
    def find(self, pages: dict) -> str | None:
        def api(method, project, region, path, body=None):
            return pages[path.split("?")[0]]
        with patch.object(agent_deploy, "_agent_registry_api", side_effect=api):
            return agent_deploy._find_in_agent_registry("p", "r", "42")

    def test_finds_the_agent_by_runtime_reference(self) -> None:
        agents = {"agents": [{"name": "projects/p/locations/r/agents/a1", "attributes": {
            "agentregistry.googleapis.com/system/RuntimeReference": {"uri": "//x/reasoningEngines/42"}}}]}
        self.assertEqual(self.find({"agents": agents}), "projects/p/locations/r/agents/a1")

    def test_matches_services_by_interface_url_not_by_substring(self) -> None:
        svc = {"name": "services/s1", "interfaces": [{"url": "https://x/reasoningEngines/42:query"}]}
        other = {"name": "services/s2", "description": "mentions reasoningEngines/42 only in text"}
        self.assertEqual(self.find({"agents": {}, "services": {"services": [other, svc]}}), "services/s1")
        self.assertIsNone(self.find({"agents": {}, "services": {"services": [other]}}))

    def test_api_errors_are_not_swallowed(self) -> None:
        with patch.object(agent_deploy, "_agent_registry_api", side_effect=RuntimeError("403")):
            with self.assertRaises(RuntimeError):
                agent_deploy._find_in_agent_registry("p", "r", "42")


if __name__ == "__main__":
    unittest.main()
