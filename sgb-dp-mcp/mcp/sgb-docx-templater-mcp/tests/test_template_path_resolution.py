"""The MCP package must resolve its Word template without depending on the
external MISC/ directory (that dependency broke the Agent Engine deploy,
which stages only the package folder, not its siblings)."""

from __future__ import annotations

import importlib
import os
import sys
import unittest
from pathlib import Path

_MCP_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_MCP_SRC) not in sys.path:
    sys.path.insert(0, str(_MCP_SRC))


class TestTemplatePathResolution(unittest.TestCase):
    def setUp(self) -> None:
        os.environ.pop("DOCX_TEMPLATE_PATH", None)
        import docx_templater_mcp.server as server_module

        self.server = importlib.reload(server_module)

    def tearDown(self) -> None:
        os.environ.pop("DOCX_TEMPLATE_PATH", None)

    def test_bundled_template_exists_on_disk(self) -> None:
        path = self.server._bundled_template_path()
        self.assertTrue(
            os.path.exists(path),
            f"Expected the package-bundled template to exist at {path}",
        )

    def test_get_template_path_uses_bundled_default_without_env_override(self) -> None:
        path = self.server._get_template_path()
        self.assertTrue(os.path.exists(path))
        self.assertEqual(os.path.abspath(path), os.path.abspath(self.server._bundled_template_path()))

    def test_docx_template_path_env_var_overrides_bundled_default(self) -> None:
        override = os.path.join(os.path.dirname(__file__), "setup_dummy_template.py")
        os.environ["DOCX_TEMPLATE_PATH"] = override
        import docx_templater_mcp.server as server_module

        reloaded = importlib.reload(server_module)
        self.assertEqual(reloaded._get_template_path(), override)


if __name__ == "__main__":
    unittest.main()
