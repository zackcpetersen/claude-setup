"""Hygiene checks for this repo's instruction files. Run: python3 -m unittest bin/tests/test_prompt_hygiene.py

Three mechanical rules, each cheap and quiet on a clean tree (the code is in bin/setup-lint):
  a. No em-dash or en-dash in any tracked text file.
  b. Paths named in instruction files exist in the repo.
  c. A backticked heading named next to a repo file exists in that file.
Duplicated rules and shouting are judgment calls, so they are left to the prompt audits
described in the repo's CLAUDE.md, not checked here.
"""

import importlib.machinery
import importlib.util
import tempfile
import unittest
from pathlib import Path

# The checks live in bin/setup-lint, so the repo's tests and `~/bin/setup-lint` on an install run the same code.
REPO = Path(__file__).resolve().parents[2]
_loader = importlib.machinery.SourceFileLoader("setup_lint", str(REPO / "bin" / "setup-lint"))
_spec = importlib.util.spec_from_loader("setup_lint", _loader)
L = importlib.util.module_from_spec(_spec)
_loader.exec_module(L)
DASHES, tracked_files, is_instruction_file = L.DASHES, L.tracked_files, L.is_instruction_file
dash_hits, dead_path_hits, section_ref_hits = L.dash_hits, L.dead_path_hits, L.section_ref_hits


class SeededRules(unittest.TestCase):
    """Each rule fires on a bad temp file and stays quiet on a good one."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for rel in ("bin/tidy", "config/tidy.example.md", "bin/worktree-config.example.json", "skills/x/notes.md"):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text("### Tidy\n- Weekly: Fri\n")

    def write(self, rel, text):
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(text)
        return [rel]

    def test_dashes(self):
        self.assertEqual(dash_hits(self.root, self.write("a.md", "plain - hyphen\n")), [])
        self.assertEqual(dash_hits(self.root, self.write("b.md", f"one{DASHES[0]}two\n")), ["b.md:1"])
        self.assertEqual(dash_hits(self.root, self.write("c.md", f"1{DASHES[1]}2\n")), ["c.md:1"])

    def test_dead_paths_quiet(self):
        good = ("Run `~/bin/tidy scan`, read ~/.claude/config/tidy.md and skills/x/notes.md.\n"
                "Config: ~/bin/.worktree-config.json. #!/usr/bin/env python3\n"
                "Placeholders: skills/<name>/SKILL.md, commands/*.md, ~/.claude/plans/x.md\n")
        self.assertEqual(dead_path_hits(self.root, self.write("commands/ok.md", good)), [])

    def test_dead_paths_fire(self):
        bad = "Run `~/bin/start-ticket`, read ~/.claude/config/gone.md and (skills/x/missing.md).\n"
        self.assertEqual(dead_path_hits(self.root, self.write("commands/bad.md", bad)),
                         ["commands/bad.md:1: ~/bin/start-ticket", "commands/bad.md:1: ~/.claude/config/gone.md",
                          "commands/bad.md:1: skills/x/missing.md"])

    def test_installed_paths_quiet(self):
        self.write("commands/pr.md", "x\n")
        good = "Run `~/.claude/skills/x/notes.md`, the skill at ~/.claude/skills/x and (~/.claude/commands/pr).\n"
        self.assertEqual(dead_path_hits(self.root, self.write("skills/x/SKILL.md", good)), [])

    def test_installed_paths_fire(self):
        bad = "Read `~/.claude/skills/ghost/SKILL.md` first.\n"
        self.assertEqual(dead_path_hits(self.root, self.write("commands/g.md", bad)),
                         ["commands/g.md:1: ~/.claude/skills/ghost/SKILL.md"])

    def test_section_refs_quiet(self):
        good = ("Read the `### Tidy` section of `~/.claude/config/tidy.md`.\n"
                "Read `~/.claude/config/tidy.md` (its `### Tidy` section).\n"
                "A `## Heading` far from any file is not a reference, " + "x" * 100 + " skills/x/notes.md\n")
        self.assertEqual(section_ref_hits(self.root, self.write("skills/x/SKILL.md", good)), [])

    def test_section_refs_prefix_match(self):
        (self.root / "config/tidy.example.md").write_text("### Tidy (optional)\n")
        line = "The `### Tidy` section of ~/.claude/config/tidy.md.\n"
        self.assertEqual(section_ref_hits(self.root, self.write("commands/p.md", line)), [])

    def test_section_refs_fire(self):
        bad = "Read the `### Missing` section of `~/.claude/config/tidy.md`.\n"
        self.assertEqual(section_ref_hits(self.root, self.write("commands/s.md", bad)),
                         ["commands/s.md:1: ### Missing not in config/tidy.example.md"])


class RealRepo(unittest.TestCase):
    """The rules pass on the repo as it stands."""

    @classmethod
    def setUpClass(cls):
        cls.files = tracked_files(REPO)
        if cls.files is None:
            raise unittest.SkipTest("git cannot list tracked files here (no .git?)")
        cls.instructions = [f for f in cls.files if is_instruction_file(f) and (REPO / f).is_file()]

    def test_scope_is_not_empty(self):
        self.assertGreater(len(self.instructions), 20)
        self.assertIn("commands/pr.md", self.instructions)

    def test_no_dashes(self):
        self.assertEqual(dash_hits(REPO, self.files), [])

    def test_no_dead_paths(self):
        self.assertEqual(dead_path_hits(REPO, self.instructions), [])

    def test_section_refs_resolve(self):
        self.assertEqual(section_ref_hits(REPO, self.instructions), [])


if __name__ == "__main__":
    unittest.main()
