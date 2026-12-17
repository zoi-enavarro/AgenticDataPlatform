"""Unit tests for create_model_bump_pr.py."""

from __future__ import annotations

import io
import json
import os
import unittest
from unittest.mock import MagicMock, patch
import urllib.error

from scripts.create_model_bump_pr import create_azure_pr, main


class TestCreateModelBumpPR(unittest.TestCase):
    def test_missing_env_vars_exits_0(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            stdout_capture = io.StringIO()
            with patch("sys.stdout", stdout_capture):
                code = create_azure_pr(
                    title="Test PR",
                    description="Test Desc",
                    source_branch="feat/model-bump",
                )
            self.assertEqual(code, 0)
            self.assertIn("Skipping PR creation (local / dry-run execution)", stdout_capture.getvalue())

    @patch("urllib.request.urlopen")
    def test_create_azure_pr_success(self, mock_urlopen) -> None:
        env = {
            "SYSTEM_COLLECTIONURI": "https://dev.azure.com/sgb-org/",
            "SYSTEM_TEAMPROJECT": "sgb-project",
            "BUILD_REPOSITORY_ID": "repo-guid-123",
            "SYSTEM_ACCESSTOKEN": "secret-token-abc",
        }
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps({
            "pullRequestId": 42,
            "url": "https://dev.azure.com/sgb-org/sgb-project/_git/repo-guid-123/pullrequest/42",
        }).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_response

        with patch.dict(os.environ, env, clear=True):
            stdout_capture = io.StringIO()
            with patch("sys.stdout", stdout_capture):
                code = create_azure_pr(
                    title="feat(model): bump flash",
                    description="Automated model bump",
                    source_branch="feat/model-bump-gemini-3.9-flash",
                    target_branch="main",
                    is_draft=False,
                )

        self.assertEqual(code, 0)
        self.assertIn("Successfully created Pull Request #42", stdout_capture.getvalue())

        # Verify call arguments
        req = mock_urlopen.call_args[0][0]
        self.assertEqual(
            req.full_url,
            "https://dev.azure.com/sgb-org/sgb-project/_apis/git/repositories/repo-guid-123/pullrequests?api-version=7.1",
        )
        self.assertEqual(req.headers.get("Authorization"), "Bearer secret-token-abc")
        payload = json.loads(req.data.decode("utf-8"))
        self.assertEqual(payload["sourceRefName"], "refs/heads/feat/model-bump-gemini-3.9-flash")
        self.assertEqual(payload["targetRefName"], "refs/heads/main")
        self.assertEqual(payload["title"], "feat(model): bump flash")
        self.assertEqual(payload["description"], "Automated model bump")
        self.assertFalse(payload["isDraft"])

    @patch("urllib.request.urlopen")
    def test_create_azure_pr_http_error(self, mock_urlopen) -> None:
        env = {
            "SYSTEM_COLLECTIONURI": "https://dev.azure.com/sgb-org/",
            "SYSTEM_TEAMPROJECT": "sgb-project",
            "BUILD_REPOSITORY_ID": "repo-guid-123",
            "SYSTEM_ACCESSTOKEN": "secret-token-abc",
        }
        mock_err = urllib.error.HTTPError(
            url="http://mock",
            code=409,
            msg="Conflict",
            hdrs=None,
            fp=io.BytesIO(b'{"message": "A pull request already exists"}'),
        )
        mock_urlopen.side_effect = mock_err

        with patch.dict(os.environ, env, clear=True):
            stderr_capture = io.StringIO()
            with patch("sys.stderr", stderr_capture):
                code = create_azure_pr(
                    title="feat: bump",
                    description="desc",
                    source_branch="feat/bump",
                )

        self.assertEqual(code, 1)
        self.assertIn("HTTP 409", stderr_capture.getvalue())

    def test_main_cli_arguments(self) -> None:
        with patch("scripts.create_model_bump_pr.create_azure_pr") as mock_create:
            mock_create.return_value = 0
            ret = main(["Title", "Description", "feat/my-branch", "true"])
            self.assertEqual(ret, 0)
            mock_create.assert_called_once_with(
                title="Title",
                description="Description",
                source_branch="feat/my-branch",
                target_branch="main",
                is_draft=True,
            )

    def test_main_cli_missing_args(self) -> None:
        stderr_capture = io.StringIO()
        with patch("sys.stderr", stderr_capture):
            ret = main(["Only Title"])
        self.assertEqual(ret, 1)
        self.assertIn("Usage:", stderr_capture.getvalue())


if __name__ == "__main__":
    unittest.main()
