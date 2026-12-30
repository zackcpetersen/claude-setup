"""install.sh: an edited installed file is backed up and replaced, never skipped, and an older backup is never
overwritten. Runs the real script against a throwaway HOME."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


class InstallBackups(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.home = Path(self._td.name)
        self.styles = self.home / ".claude/output-styles"
        self.styles.mkdir(parents=True)
        (self.home / ".claude/CLAUDE.md").write_text("mine\n")  # an existing install: no config copies

    def install(self):
        env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
        env["HOME"] = str(self.home)
        run = subprocess.run(["bash", str(REPO / "install.sh")], env=env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout

    def test_edited_style_is_backed_up_then_linked(self):
        style = self.styles / "eli5.md"
        style.write_text("my own edit\n")
        out = self.install()
        self.assertTrue(style.is_symlink())
        self.assertEqual(style.resolve(), (REPO / "output-styles/eli5.md").resolve())
        self.assertEqual((self.styles / "eli5.md.bak").read_text(), "my own edit\n")
        self.assertIn(f"Backed up your edited {style} to {style}.bak", out)

    def test_older_backup_is_never_overwritten(self):
        style = self.styles / "eli5.md"
        (self.styles / "eli5.md.bak").write_text("first backup\n")
        style.write_text("second edit\n")
        out = self.install()
        self.assertEqual((self.styles / "eli5.md.bak").read_text(), "first backup\n")
        stamped = [p for p in self.styles.glob("eli5.md.bak.*")]
        self.assertEqual(len(stamped), 1)
        self.assertEqual(stamped[0].read_text(), "second edit\n")
        self.assertIn(f"to {stamped[0]} and replaced it", out)

    def test_identical_copy_is_replaced_without_a_backup(self):
        style = self.styles / "eli5.md"
        style.write_text((REPO / "output-styles/eli5.md").read_text())
        out = self.install()
        self.assertTrue(style.is_symlink())
        self.assertFalse(list(self.styles.glob("eli5.md.bak*")))
        self.assertNotIn("Backed up", out)


if __name__ == "__main__":
    unittest.main()
