"""Unit tests for tools.connectors validation in agent manifest."""

from __future__ import annotations

import unittest

from sgb_ge_connectors.manifest import validate_connector_manifest


def _base_manifest(**extra) -> dict:
    m = {
        "schema_version": 2,
        "template_version": "1.0.0",
        "name": "test_agent",
        "display_name": "test-agent",
        "tools": {
            "own": [],
            "mcp": [],
            "google": [],
            "apis": [],
            "agents": [],
        },
    }
    m.update(extra)
    return m


class TestConnectorManifestValidation(unittest.TestCase):
    def test_manifest_without_connectors_is_valid(self) -> None:
        m = _base_manifest()
        self.assertEqual(validate_connector_manifest(m), [])

    def test_manifest_with_valid_connectors_passes(self) -> None:
        m = _base_manifest(
            tools={
                "own": [],
                "mcp": [],
                "google": [],
                "apis": [],
                "agents": [],
                "connectors": [
                    {
                        "name": "outlook",
                        "capabilities": ["read_mail", "download_attachments"],
                    },
                    {
                        "name": "onedrive",
                        "capabilities": ["read_files"],
                    },
                    {
                        "name": "sharepoint",
                        "capabilities": ["read_documents"],
                    },
                ],
            }
        )
        self.assertEqual(validate_connector_manifest(m), [])

    def test_unknown_connector_name_rejected(self) -> None:
        m = _base_manifest(
            tools={
                "own": [],
                "mcp": [],
                "google": [],
                "apis": [],
                "agents": [],
                "connectors": [
                    {"name": "salesforce", "capabilities": ["read_mail"]},
                ],
            }
        )
        problems = validate_connector_manifest(m)
        self.assertTrue(
            any("tools.connectors 'salesforce' must be one of" in p for p in problems),
            problems,
        )

    def test_empty_capabilities_rejected(self) -> None:
        m = _base_manifest(
            tools={
                "own": [],
                "mcp": [],
                "google": [],
                "apis": [],
                "agents": [],
                "connectors": [
                    {"name": "outlook", "capabilities": []},
                ],
            }
        )
        problems = validate_connector_manifest(m)
        self.assertTrue(
            any("needs a non-empty capabilities list" in p for p in problems),
            problems,
        )

    def test_unknown_capability_rejected(self) -> None:
        m = _base_manifest(
            tools={
                "own": [],
                "mcp": [],
                "google": [],
                "apis": [],
                "agents": [],
                "connectors": [
                    {"name": "outlook", "capabilities": ["non_existent_tool"]},
                ],
            }
        )
        problems = validate_connector_manifest(m)
        self.assertTrue(
            any("Invalid capability 'non_existent_tool'" in p for p in problems),
            problems,
        )

    def test_blocked_capability_rejected(self) -> None:
        for blocked_tool, conn_name in (
            ("send_mail", "outlook"),
            ("delete_file", "onedrive"),
            ("delete_document", "sharepoint"),
        ):
            m = _base_manifest(
                tools={
                    "own": [],
                    "mcp": [],
                    "google": [],
                    "apis": [],
                    "agents": [],
                    "connectors": [
                        {"name": conn_name, "capabilities": [blocked_tool]},
                    ],
                }
            )
            problems = validate_connector_manifest(m)
            self.assertTrue(
                any(f"blocked by platform policy" in p for p in problems),
                f"Expected blocked tool error for {blocked_tool} in {problems}",
            )

    def test_invalid_connectors_type_rejected(self) -> None:
        m = _base_manifest(
            tools={
                "own": [],
                "mcp": [],
                "google": [],
                "apis": [],
                "agents": [],
                "connectors": "not-a-list",
            }
        )
        problems = validate_connector_manifest(m)
        self.assertTrue(
            any("tools.connectors must be a list" in p for p in problems),
            problems,
        )


if __name__ == "__main__":
    unittest.main()
