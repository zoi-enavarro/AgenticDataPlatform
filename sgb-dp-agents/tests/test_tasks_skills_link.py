"""`.claude/skills` is a relative symlink to `../.agents/skills`; check-skills guards it."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tasks

REPO_ROOT = Path(__file__).resolve().parents[1]


def _can_symlink() -> bool:
    try:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            src.touch()
            dst = Path(td) / "dst"
            os.symlink(src, dst)
            return dst.is_symlink()
    except (OSError, NotImplementedError):
        return False


CAN_SYMLINK = _can_symlink()
REPO_HAS_SYMLINK = (REPO_ROOT / ".claude" / "skills").is_symlink()


class TestSkillsLink(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        skill = self.root / ".agents" / "skills" / "demo"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: demo\ndescription: x\n---\n", encoding="utf-8")
        (self.root / ".claude").mkdir()
        self.link = self.root / ".claude" / "skills"
        for name, value in (
            ("SKILLS_SRC", self.root / ".agents" / "skills"),
            ("SKILLS_LINK", self.link),
        ):
            patcher = patch.object(tasks, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _check(self) -> tuple[int, str]:
        with patch("sys.stdout", new_callable=io.StringIO) as printed:
            return tasks.check_skills(), printed.getvalue()

    @unittest.skipUnless(CAN_SYMLINK, "Symlinks not supported (e.g. Windows without Developer Mode)")
    def test_relative_symlink_passes(self) -> None:
        os.symlink("../.agents/skills", self.link)
        code, out = self._check()
        self.assertEqual(code, 0, out)

    def test_missing_link_fails(self) -> None:
        code, out = self._check()
        self.assertEqual(code, 1)
        self.assertIn("must be a symlink", out)

    def test_copied_folder_fails(self) -> None:
        (self.link / "demo").mkdir(parents=True)
        code, out = self._check()
        self.assertEqual(code, 1)
        self.assertIn("must be a symlink", out)

    def test_text_file_checked_out_from_a_symlink_fails(self) -> None:
        self.link.write_text("../.agents/skills", encoding="utf-8")
        code, _ = self._check()
        self.assertEqual(code, 1)

    @unittest.skipUnless(CAN_SYMLINK, "Symlinks not supported (e.g. Windows without Developer Mode)")
    def test_link_to_another_target_fails(self) -> None:
        os.symlink(str(self.root / ".agents" / "skills"), self.link)
        code, out = self._check()
        self.assertEqual(code, 1)
        self.assertIn("expected '../.agents/skills'", out)

    def test_sync_skills_is_gone(self) -> None:
        self.assertFalse(hasattr(tasks, "sync_skills"))
        with self.assertRaises(SystemExit):
            tasks.main(["sync-skills"])

    @unittest.skipUnless(
        REPO_HAS_SYMLINK,
        ".claude/skills is not a symlink (e.g. Windows checkout without core.symlinks / Developer Mode)",
    )
    def test_this_repo_has_the_symlink(self) -> None:
        link = REPO_ROOT / ".claude" / "skills"
        self.assertTrue(link.is_symlink())
        self.assertEqual(os.readlink(link), "../.agents/skills")
        self.assertTrue((link / "add-tool" / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
