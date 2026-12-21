"""Hygiene checks for this repo's instruction files. Run: python3 -m unittest bin/tests/test_prompt_hygiene.py

Three mechanical rules, each cheap and quiet on a clean tree:
  a. No em-dash or en-dash in any tracked text file.
  b. Paths named in instruction files exist in the repo.
  c. A backticked heading named next to a repo file exists in that file.
Duplicated rules and shouting are judgment calls, so they are left to the prompt audits
described in the repo's CLAUDE.md, not checked here.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DASHES = (chr(0x2014), chr(0x2013))  # em-dash, en-dash; built from code points so this file has neither
TOP_DIRS = ("bin", "skills", "commands", "plugins", "config", "output-styles", "claude-md")
BEFORE = r"(?:(?<=[\s`(\[])|^)"  # a path starts after whitespace, a backtick or a bracket, so /usr/bin/env is not read as bin/env
NAME = r"[A-Za-z0-9_.\-]+"
BIN_REF = re.compile(BEFORE + r"~/bin/(" + NAME + ")")
CONFIG_REF = re.compile(BEFORE + r"~/\.claude/config/(" + NAME + ")")
REPO_REF = re.compile(BEFORE + r"((?:" + "|".join(TOP_DIRS) + r")/[A-Za-z0-9_.\-/<>*{}]+)")
INSTALLED_REF = re.compile(BEFORE + r"~/\.claude/((?:skills|commands|output-styles)/[A-Za-z0-9_.\-/<>*{}]+)")  # linked from the repo
SKILL_DIR_REF = re.compile(r"<skill_dir>/(" + NAME + ")")
HEADING_REF = re.compile(r"`(#{2,6} [^`<]+)`")
PAIR_WINDOW = 80  # a heading and a file count as one reference only when this close on the line


def tracked_files(root):
    """Tracked files, or None when git cannot list them (for example a copy without .git)."""
    try:
        r = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True)
    except OSError:
        return None
    return [f for f in r.stdout.splitlines() if f] if r.returncode == 0 else None


def is_instruction_file(rel):
    parts = Path(rel).parts
    if "tests" in parts or "fixtures" in parts:
        return False
    if rel.startswith(("output-styles/", "commands/")):
        return True
    if rel.startswith("skills/") and rel.endswith(".md"):
        return True
    if rel.startswith("plugins/") and "skills" in parts and rel.endswith(".md"):
        return True
    if re.match(r"plugins/[^/]+/hooks/", rel):
        return True
    return rel in ("CLAUDE.md", "claude-md/CLAUDE.md.template") or bool(re.match(r"config/[^/]+\.example\.", rel))


def example_name(name):
    """worktree-config.json -> worktree-config.example.json; a leading dot is dropped first."""
    p = Path(name.lstrip("."))
    return p.stem + ".example" + p.suffix if p.suffix else None


def lines(root, rel):
    return enumerate((root / rel).read_text(errors="replace").splitlines(), 1)


def dash_hits(root, files):
    hits = []
    for rel in files:
        data = (root / rel).read_bytes()
        if b"\0" in data:
            continue
        try:
            text = data.decode()
        except UnicodeDecodeError:
            continue
        hits += [f"{rel}:{i}" for i, line in enumerate(text.splitlines(), 1) if any(d in line for d in DASHES)]
    return hits


def dead_path_hits(root, files):
    hits = []
    for rel in files:
        for i, line in lines(root, rel):
            for m in BIN_REF.finditer(line):
                name = m.group(1).rstrip(".,:;")
                candidates = [name, name + ".example", example_name(name)]
                if not any(c and (root / "bin" / c).exists() for c in candidates):
                    hits.append(f"{rel}:{i}: ~/bin/{name}")
            for m in CONFIG_REF.finditer(line):
                name = m.group(1).rstrip(".,:;")
                ex = example_name(name)
                if not (ex and (root / "config" / ex).exists()):
                    hits.append(f"{rel}:{i}: ~/.claude/config/{name}")
            for m in REPO_REF.finditer(line):
                path = m.group(1).rstrip(".,:;/)")
                if any(c in path for c in "<>*{}"):  # placeholders and globs are not real paths
                    continue
                if not (root / path).exists():
                    hits.append(f"{rel}:{i}: {path}")
            for m in INSTALLED_REF.finditer(line):
                path = m.group(1).rstrip(".,:;/)")
                if any(c in path for c in "<>*{}"):
                    continue
                if not ((root / path).exists() or (root / (path + ".md")).exists()):
                    hits.append(f"{rel}:{i}: ~/.claude/{path}")
    return hits


def file_refs(rel, line):
    """(start, end, repo path) for each repo file a line names, mapped from its installed form."""
    refs = []
    for m in CONFIG_REF.finditer(line):
        ex = example_name(m.group(1).rstrip(".,:;"))
        if ex:
            refs.append((m.start(), m.end(), f"config/{ex}"))
    for m in REPO_REF.finditer(line):
        refs.append((m.start(), m.end(), m.group(1).rstrip(".,:;/)")))
    for m in INSTALLED_REF.finditer(line):
        refs.append((m.start(), m.end(), m.group(1).rstrip(".,:;/)")))
    for m in SKILL_DIR_REF.finditer(line):
        refs.append((m.start(), m.end(), str(Path(rel).parent / m.group(1).rstrip(".,:;"))))
    return refs


def section_ref_hits(root, files):
    hits = []
    for rel in files:
        for i, line in lines(root, rel):
            refs = file_refs(rel, line)
            for h in HEADING_REF.finditer(line):
                near = [(min(abs(h.start() - e), abs(s - h.end())), path) for s, e, path in refs]
                near = [x for x in near if x[0] <= PAIR_WINDOW]
                if not near:
                    continue
                target = root / min(near)[1]
                heading = h.group(1).strip()
                if not target.is_file():
                    continue  # a missing file is rule b's finding
                found = any(t.strip() == heading or t.startswith(heading + " ") for t in target.read_text(errors="replace").splitlines())
                if not found:
                    hits.append(f"{rel}:{i}: {heading} not in {min(near)[1]}")
    return hits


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
