"""Tests of agent_deploy._detach_agent_gateway: taking an engine off the Agent Gateway before a no-gateway deploy."""

from __future__ import annotations

import io
import unittest
from unittest.mock import patch

import agent_deploy

ENGINE = "projects/p/locations/europe-west1/reasoningEngines/42"


def _engine(gateway: bool) -> dict:
    spec = {"deploymentSpec": {"env": []}}
    if gateway:
        spec["deploymentSpec"]["agentGatewayConfig"] = {}
    return {"name": ENGINE, "spec": spec}


class TestDetachAgentGateway(unittest.TestCase):
    def _run(self, get_responses, patch_response=None):
        with patch.object(agent_deploy, "_vertex_get", side_effect=get_responses) as mock_get, \
                patch.object(agent_deploy, "_vertex_patch", return_value=patch_response) as mock_patch, \
                patch("time.sleep"), patch("sys.stdout", io.StringIO()):
            agent_deploy._detach_agent_gateway("p", "europe-west1", "42", poll=0)
        return mock_get, mock_patch

    def test_nothing_to_do_without_a_gateway_config(self) -> None:
        _, mock_patch = self._run([_engine(False)])
        mock_patch.assert_not_called()

    def test_an_empty_gateway_config_is_removed_and_the_operation_awaited(self) -> None:
        mock_get, mock_patch = self._run(
            [_engine(True), {"name": "ops/1", "done": True}, _engine(False)],
            patch_response={"name": "ops/1", "done": False},
        )
        mock_patch.assert_called_once_with(
            "p", "europe-west1", ENGINE, "spec.deployment_spec.agent_gateway_config", {"spec": {"deploymentSpec": {}}}
        )
        self.assertEqual(mock_get.call_args_list[1][0][2], "ops/1")

    def test_a_config_that_survives_the_update_is_an_error(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "still set"):
            self._run([_engine(True), _engine(True)], patch_response={"name": "ops/1", "done": True})

    def test_a_failed_operation_is_an_error(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "operation failed"):
            self._run([_engine(True)], patch_response={"name": "ops/1", "done": True, "error": {"code": 9}})


if __name__ == "__main__":
    unittest.main()
