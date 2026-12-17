"""Tests of agent_deploy.py smoke: the live stream_query probe the pipeline runs after verify."""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

import agent_deploy

from test_rollback_engine_history import AGENT_YAML


class TestSmoke(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.agents_dir = root / "agents"
        self.agent_dir = self.agents_dir / "sgb_example_agent"
        self.agent_dir.mkdir(parents=True)
        (self.agent_dir / "agent.yaml").write_text(AGENT_YAML, encoding="utf-8")
        self.patches = [
            patch.object(agent_deploy, "ROOT", root),
            patch.object(agent_deploy, "AGENTS_DIR", self.agents_dir),
            patch.object(agent_deploy, "_access_token", return_value=(True, "token")),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        self.temp.cleanup()

    def _smoke(self, **kwargs) -> tuple[int, str]:
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            ret = agent_deploy.smoke_agent("sgb_example_agent", "dev", "live", **kwargs)
        return ret, buf.getvalue()

    def test_a_200_answer_passes_and_the_query_carries_a_user(self) -> None:
        response = MagicMock(status=200)
        response.read.return_value = b'{"content": "pong"}'
        response.__enter__.return_value = response
        with patch("urllib.request.urlopen", return_value=response) as mock_open:
            ret, out = self._smoke(prompt="hello")
        self.assertEqual(ret, 0)
        self.assertIn("OK   engine answered HTTP 200", out)
        request = mock_open.call_args[0][0]
        self.assertEqual(
            request.full_url,
            "https://europe-west1-aiplatform.googleapis.com/v1/projects/ssg-prj-agents-dev/locations/europe-west1"
            "/reasoningEngines/222:streamQuery",
        )
        body = json.loads(request.data)
        self.assertEqual(body["class_method"], "stream_query")
        self.assertEqual(body["input"], {"message": "hello", "user_id": agent_deploy.SMOKE_USER})

    def test_an_http_error_fails(self) -> None:
        error = urllib.error.HTTPError("http://x", 400, "Bad Request", {}, io.BytesIO(b"INVALID_ARGUMENT"))
        with patch("urllib.request.urlopen", side_effect=error):
            ret, out = self._smoke()
        self.assertEqual(ret, 1)
        self.assertIn("FAIL engine answered HTTP 400: INVALID_ARGUMENT", out)

    def test_the_engine_comes_from_gcs_state_when_agent_yaml_has_none(self) -> None:
        (self.agent_dir / "agent.yaml").write_text(AGENT_YAML.replace('engine: "222"', 'engine: ""'), encoding="utf-8")
        response = MagicMock(status=200)
        response.read.return_value = b"{}"
        response.__enter__.return_value = response
        with patch.object(agent_deploy, "_load_engine_state", return_value="333"), \
                patch("urllib.request.urlopen", return_value=response) as mock_open:
            ret, _ = self._smoke()
        self.assertEqual(ret, 0)
        self.assertTrue(mock_open.call_args[0][0].full_url.endswith("/reasoningEngines/333:streamQuery"))

    def test_no_engine_fails_without_a_query(self) -> None:
        (self.agent_dir / "agent.yaml").write_text(AGENT_YAML.replace('engine: "222"', 'engine: ""'), encoding="utf-8")
        with patch.object(agent_deploy, "_load_engine_state", return_value=""), \
                patch("urllib.request.urlopen") as mock_open:
            ret, out = self._smoke()
        self.assertEqual(ret, 1)
        self.assertIn("FAIL no engine ID", out)
        mock_open.assert_not_called()

    def test_cli_smoke_subcommand(self) -> None:
        with patch.object(agent_deploy, "smoke_agent", return_value=0) as mock_smoke:
            ret = agent_deploy.main(["smoke", "sgb_example_agent", "--env", "prod", "--prompt", "hi"])
        self.assertEqual(ret, 0)
        mock_smoke.assert_called_once_with("sgb_example_agent", "prod", "live", "hi")


if __name__ == "__main__":
    unittest.main()
