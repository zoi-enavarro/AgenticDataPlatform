"""Unit tests for verify_ado_approval_check (four-eyes Approval gate on ADO environment)."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import agent_deploy


class TestDeployApprovalGate(unittest.TestCase):
    def test_missing_access_token_fails_closed(self) -> None:
        buf = io.StringIO()
        with patch.dict("os.environ", {"SYSTEM_ACCESSTOKEN": ""}, clear=False):
            with redirect_stdout(buf):
                rc = agent_deploy.verify_ado_approval_check(ado_env="prod")
        self.assertEqual(rc, 1)
        self.assertIn("SYSTEM_ACCESSTOKEN", buf.getvalue())

    def test_environment_not_found_fails_closed(self) -> None:
        buf = io.StringIO()
        with patch.dict("os.environ", {"SYSTEM_ACCESSTOKEN": "fake-token"}, clear=False):
            with patch.object(agent_deploy, "_ado_get_json", return_value={"count": 0, "value": []}):
                with redirect_stdout(buf):
                    rc = agent_deploy.verify_ado_approval_check(ado_env="prod")
        self.assertEqual(rc, 1)
        self.assertIn("Environment 'prod' not found", buf.getvalue())

    def test_no_approval_check_fails_closed(self) -> None:
        buf = io.StringIO()
        def fake_ado_get(url: str, token: str) -> dict:
            if "distributedtask/environments" in url:
                return {"count": 1, "value": [{"id": 42, "name": "prod"}]}
            return {"count": 0, "value": []}

        with patch.dict("os.environ", {"SYSTEM_ACCESSTOKEN": "fake-token"}, clear=False):
            with patch.object(agent_deploy, "_ado_get_json", side_effect=fake_ado_get):
                with redirect_stdout(buf):
                    rc = agent_deploy.verify_ado_approval_check(ado_env="prod")
        self.assertEqual(rc, 1)
        self.assertIn("No 'Approval' check found", buf.getvalue())

    def test_approval_check_with_requester_cannot_be_approver_false_fails_closed(self) -> None:
        buf = io.StringIO()
        payload = {
            "count": 1,
            "value": [
                {
                    "id": 1,
                    "type": {"id": "8c6f20a7-a545-4486-9777-f45d2f7a6e5d", "name": "Approval"},
                    "settings": {
                        "requesterCannotBeApprover": False,
                        "minRequiredApprovers": 1,
                    },
                }
            ],
        }
        with patch.dict("os.environ", {"SYSTEM_ACCESSTOKEN": "fake-token"}, clear=False):
            with patch.object(agent_deploy, "_ado_get_json", return_value=payload):
                with redirect_stdout(buf):
                    rc = agent_deploy.verify_ado_approval_check(ado_env="prod")
        self.assertEqual(rc, 1)
        self.assertIn("requesterCannotBeApprover", buf.getvalue())

    def test_approval_check_with_requester_cannot_be_approver_true_passes(self) -> None:
        buf = io.StringIO()
        payload = {
            "count": 1,
            "value": [
                {
                    "id": 1,
                    "type": {"id": "8c6f20a7-a545-4486-9777-f45d2f7a6e5d", "name": "Approval"},
                    "settings": {
                        "requesterCannotBeApprover": True,
                        "minRequiredApprovers": 1,
                        "approvers": [{"displayName": "Release Gatekeepers"}],
                    },
                }
            ],
        }
        with patch.dict("os.environ", {"SYSTEM_ACCESSTOKEN": "fake-token"}, clear=False):
            with patch.object(agent_deploy, "_ado_get_json", return_value=payload):
                with redirect_stdout(buf):
                    rc = agent_deploy.verify_ado_approval_check(ado_env="prod")
        self.assertEqual(rc, 0)
        self.assertIn("Verified four-eyes Approval check", buf.getvalue())

    def test_non_prod_environment_logs_optional_and_passes(self) -> None:
        buf = io.StringIO()
        with patch.dict("os.environ", {"SYSTEM_ACCESSTOKEN": ""}, clear=False):
            with redirect_stdout(buf):
                rc = agent_deploy.verify_ado_approval_check(ado_env="dev")
        self.assertEqual(rc, 0)
        self.assertIn("optional", buf.getvalue().lower())

    def test_cli_check_approval_command(self) -> None:
        buf = io.StringIO()
        with patch.dict("os.environ", {"SYSTEM_ACCESSTOKEN": ""}, clear=False):
            with redirect_stdout(buf):
                rc = agent_deploy.main(["check-approval", "--ado-env", "dev"])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
