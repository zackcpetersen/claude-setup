"""Tests for bin/setup-map. Run: python3 -m unittest bin/tests/test_setup_map.py"""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


M = load("setup_map", REPO / "bin" / "setup-map")
L = load("setup_lint", REPO / "bin" / "setup-lint")


class FakeRepo(unittest.TestCase):
    """A small setup repo in a temp folder, with the real generator and lint copied in."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)
        self.repo = self.root / "repo"
        self.home = self.root / "home"
        (self.home / ".claude").mkdir(parents=True)
        for rel in ("bin/setup-map", "bin/setup-lint", "docs/map-template.md"):
            self.write(self.repo / rel, (REPO / rel).read_text())
        self.write(self.repo / "install.sh", "")
        self.write(self.repo / "claude-md/CLAUDE.md.template",
                   "## Which rule wins\n- This file wins, then the config files, then a skill or command for its own steps, "
                   "then memory. A one-off \"this overrides\" beats all of them.\n\n## Keeping these rules clean\n- x\n")
        self.write(self.repo / "skills/board/SKILL.md", "---\nname: board\ndescription: The day board.\n---\n"
                   "At rollover read rollover.md, then run the `tidy` skill.\n")
        self.write(self.repo / "skills/board/rollover.md", "Run the `watch` skill and `~/bin/wait-for`.\n")
        self.write(self.repo / "skills/tidy/SKILL.md", "---\nname: tidy\ndescription: Clean up.\n---\n"
                   "Run `~/bin/setup-lint --summary`; on a yes, run the `setup-audit` skill. Reads ~/.claude/config/tidy.md.\n")
        self.write(self.repo / "skills/watch/SKILL.md", "---\nname: watch\ndescription: Waits.\n---\nUses `~/bin/wait-for`.\n")
        self.write(self.repo / "skills/setup-audit/SKILL.md", "---\nname: setup-audit\ndescription: Audit.\n---\nx\n")
        self.write(self.repo / "skills/write-as-pat/SKILL.md",
                   "---\nname: write-as-pat\ndescription: Use when writing in Pat's voice.\n---\nx\n")
        self.write(self.repo / "commands/pr.md", "---\ndescription: Open a PR | with a pipe\n---\nx\n")
        self.write(self.repo / "output-styles/plain.md", "---\nname: Plain\ndescription: Plain words.\n---\nx\n")
        self.write(self.repo / "bin/wait-for", '#!/usr/bin/env python3\n"""wait-for: one background wait. More."""\n')
        self.write(self.repo / "config/tidy.example.md", "### Tidy\n")
        self.write(self.repo / "plugins/guard/.claude-plugin/plugin.json", json.dumps({"description": "Guards."}))
        self.write(self.repo / "plugins/guard/hooks/hooks.json", json.dumps({"hooks": {
            "PreToolUse": [{"matcher": "Agent", "hooks": [{"type": "command", "command": 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/guard"'}]}],
            "SessionStart": [{"hooks": [{"type": "command", "command": 'cat "${CLAUDE_PLUGIN_ROOT}/hooks/rules.md"'}]}]}}))
        self.write(self.repo / "plugins/guard/hooks/guard", "#!/bin/bash\n")
        self.write(self.repo / "plugins/guard/hooks/rules.md", "r" * 50)

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def run_map(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = M.main(["--repo-path", str(self.repo), *argv])
        return rc, out.getvalue()


class Generation(FakeRepo):
    def test_deterministic_and_complete(self):
        first, second = M.render(self.repo), M.render(self.repo)
        self.assertEqual(first, second)
        for want in ("```mermaid", "flowchart TB", "flowchart LR", "One-off: this overrides", "Must be enforced",
                     "n_board_rollover", "n_tidy --> n_bin_setup_lint", "n_tidy --> n_setup_audit",
                     "PreToolUse: `guard`", "`config/tidy.example.md` | `~/.claude/config/tidy.md` | `tidy`",
                     "`## Keeping these rules clean`", "Open a PR \\| with a pipe", "| 50 |"):
            self.assertIn(want, first)
        self.assertNotIn("Pat's", first)
        self.assertIn("the user's voice", first)
        self.assertFalse(any(d in first for d in L.DASHES))
        self.assertNotRegex(first, r"\d{4}-\d{2}-\d{2}")  # no dates, so --check stays stable

    def test_check_passes_fresh_and_fails_after_a_description_changes(self):
        self.assertEqual(self.run_map("--repo")[0], 0)
        self.assertEqual(M.check(self.repo), [])
        self.assertEqual(self.run_map("--check")[0], 0)
        self.write(self.repo / "skills/watch/SKILL.md", "---\nname: watch\ndescription: Waits longer.\n---\nx\n")
        rc, out = self.run_map("--check")
        self.assertEqual(rc, 1)
        self.assertEqual(out.strip(), "docs/MAP.md is out of date: run bin/setup-map")

    def test_lint_runs_the_same_check(self):
        self.assertEqual(L.map_current_hits(self.repo), ["docs/MAP.md is out of date: run bin/setup-map"])
        self.run_map("--repo")
        self.assertEqual(L.map_current_hits(self.repo), [])

    def test_unknown_layer_in_which_rule_wins_stops_generation(self):
        self.write(self.repo / "claude-md/CLAUDE.md.template", "## Which rule wins\n- This file wins, then the team wiki.\n")
        with self.assertRaises(M.MapError):
            M.render(self.repo)
        self.assertTrue(M.check(self.repo)[0].startswith("setup-map: "))

    def test_hook_script_keeps_only_the_file_name(self):
        self.assertEqual(M.hook_script('TOKEN=abc bash "${CLAUDE_PLUGIN_ROOT}/hooks/guard" --key sekret'), "guard")
        self.assertEqual(M.hook_script("~/bin/pr-precheck hook"), "pr-precheck")
        self.assertEqual(M.hook_script('bash -c "curl -s https://example.invalid/hooks/SECRETtok"'), "curl")
        self.assertEqual(M.hook_script('python3 -c "print(1)"'), "?")

    def test_failure_paths(self):
        self.write(self.repo / "plugins/guard/.claude-plugin/plugin.json", "{not json")
        self.write(self.repo / "plugins/guard/hooks/hooks.json", "[broken")
        self.assertIn("| `guard` |  | - |", M.render(self.repo))
        (self.repo / "docs/map-template.md").unlink()
        self.assertEqual(self.run_map("--check")[0], 1)
        self.assertEqual(self.run_map("--repo")[0], 2)
        self.assertEqual(M.check(self.repo), ["setup-map: docs/map-template.md is missing"])

    def test_tracked_files_only_and_any_parent_folder(self):
        moved = self.root / "tests" / "repo"
        shutil.copytree(self.repo, moved)
        subprocess.run(["git", "init", "-q", str(moved)], check=True)
        subprocess.run(["git", "-C", str(moved), "add", "-A"], check=True)
        before = M.render(moved)
        self.assertIn("`board`", before)  # a clone under a folder named tests still finds its items
        self.write(moved / "bin/worktree.bak", "#!/bin/bash\n# backup\n")
        self.write(moved / "skills/untracked/SKILL.md", "---\nname: untracked\ndescription: x\n---\n")
        self.assertEqual(M.render(moved), before)


class Local(FakeRepo):
    def test_local_marks_declared_undeclared_and_hides_secrets(self):
        skills = self.home / ".claude/skills"
        skills.mkdir(parents=True)
        (skills / "board").symlink_to(self.repo / "skills/board")
        self.write(skills / "mine/SKILL.md", "---\nname: mine\ndescription: My helper.\n---\n")
        self.write(skills / "stray/SKILL.md", "---\nname: stray\ndescription: Not declared.\n---\n")
        self.write(self.home / ".claude/commands/pr.md", "---\ndescription: My own pr.\n---\n")
        self.write(self.home / ".claude/config/local-rules.md",
                   "### Local rules\n- mine: addition, a helper. Why: home\n- pr: override, no drafts. Why: solo\n")
        self.write(self.home / ".claude/settings.json", json.dumps({
            "env": {"API_TOKEN": "sekret-value-123"},
            "enabledPlugins": {"guard@claude-setup": True, "other@market": True},
            "hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": "SECRET=sekret-two /x/y/my-hook.sh --pass sekret-three"}]}]}}))
        out = self.root / "new" / "folder" / "local.md"  # --out makes its folder
        rc, _ = self.run_map("--local", "--home", str(self.home), "--out", str(out))
        self.assertEqual(rc, 0)
        text = out.read_text()
        rows = {m.group(1): m.group(2) for m in re.finditer(r"^\| `([^`]+)` \| [^|]+ \| ([^|]+) \|", text.split("## This machine")[1], re.M)}
        self.assertEqual(rows["mine"].strip(), "local addition")
        self.assertEqual(rows["stray"].strip(), "UNDECLARED")
        self.assertEqual(rows["pr.md"].strip(), "DRIFT")
        self.assertEqual(rows["other@market"].strip(), "UNDECLARED")
        self.assertEqual(rows["my-hook.sh"].strip(), "UNDECLARED")
        self.assertNotIn("board", rows)  # linked to the repo: core, in the main tables
        self.assertNotIn("guard@claude-setup", rows)
        for secret in ("sekret", "API_TOKEN", "SECRET"):
            self.assertNotIn(secret, text)

    def test_local_override_is_marked(self):
        self.write(self.home / ".claude/commands/deploy.md", "---\ndescription: Deploy.\n---\n")
        self.write(self.home / ".claude/config/local-rules.md", "### Local rules\n- deploy: override, my deploy. Why: x\n")
        self.write(self.home / ".claude/settings.json", "{broken")
        rows = M.local_rows(self.home, self.repo)["rows"]
        self.assertEqual([(r["name"], r["layer"]) for r in rows], [("deploy.md", "local override")])


class RefPatterns(unittest.TestCase):
    def test_hyphenated_name_is_not_a_mention_of_its_tail(self):
        pr = M.ref_patterns("pr")
        self.assertIsNone(pr.search("the `review-pr` skill"))
        self.assertIsNone(pr.search("the review-pr skill"))
        self.assertIsNotNone(pr.search("the pr command"))
        self.assertIsNotNone(pr.search("the `pr` skill"))


class RealRepo(unittest.TestCase):
    def test_committed_map_is_current(self):
        self.assertEqual(M.check(REPO), [])


if __name__ == "__main__":
    unittest.main()
