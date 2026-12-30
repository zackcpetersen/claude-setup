"""Tests for bin/setup-lint. Run: python3 -m unittest bin/tests/test_setup_lint.py

Dashes, dead paths and section references are tested in test_prompt_hygiene.py, which runs the same code."""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import subprocess
import os
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_loader = importlib.machinery.SourceFileLoader("setup_lint", str(REPO / "bin" / "setup-lint"))
_spec = importlib.util.spec_from_loader("setup_lint", _loader)
L = importlib.util.module_from_spec(_spec)
_loader.exec_module(L)


class Tmp(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)
        self.home = self.root / "home"
        self.repo = self.root / "repo"
        (self.home / ".claude").mkdir(parents=True)
        (self.repo / "skills").mkdir(parents=True)
        (self.repo / "install.sh").write_text("")

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path


class RepoChecks(Tmp):
    def test_private_tokens(self):
        self.write(self.repo / "skills/a/SKILL.md", "Ticket ZZ-4242 and channel C0ABCDEFGHJ, ask Pat.\n")
        self.write(self.repo / "skills/b/SKILL.md", "Examples: PROJ-123, UTF-8, SHA-256, ISO-8601.\n")
        self.write(self.repo / "bin/notes.md", "ZZ-4242 outside a skill is not checked\n")
        hits = L.private_token_hits(self.repo, ["skills/a/SKILL.md", "skills/b/SKILL.md", "bin/notes.md"], ["Pat"])
        self.assertEqual(hits, ["skills/a/SKILL.md:1: ZZ-4242", "skills/a/SKILL.md:1: C0ABCDEFGHJ", "skills/a/SKILL.md:1: Pat"])

    def test_configured_voice_skill_may_name_only_its_owner(self):
        files = {
            "skills/write-as-pat/SKILL.md": "Write as Pat. Ask Pat Doe or Sam. ZZ-4242.\n",
            "skills/other/SKILL.md": "Write as Pat.\n",
            "skills/write-as-sam/SKILL.md": "Write as Sam.\n",
            "skills/write-as-mary-jo/SKILL.md": "Write as Mary Jo. Ask Mary.\n",
        }
        for rel, body in files.items():
            self.write(self.repo / rel, body)
        names = ["Pat", "Pat Doe", "Sam", "Mary Jo", "Mary"]
        hits = L.private_token_hits(self.repo, list(files), names, "write-as-pat")
        # Owner allowed only in its own configured skill; a shared first name (Pat Doe) and a teammate-named
        # folder (write-as-sam, not configured) still fail.
        self.assertEqual(hits, ["skills/write-as-pat/SKILL.md:1: ZZ-4242", "skills/write-as-pat/SKILL.md:1: Pat Doe",
                                "skills/write-as-pat/SKILL.md:1: Sam", "skills/other/SKILL.md:1: Pat",
                                "skills/write-as-sam/SKILL.md:1: Sam", "skills/write-as-mary-jo/SKILL.md:1: Mary Jo",
                                "skills/write-as-mary-jo/SKILL.md:1: Mary"])
        # A hyphenated owner, when it is the configured skill: the full name passes, a shorter one does not.
        hits = L.private_token_hits(self.repo, ["skills/write-as-mary-jo/SKILL.md"], names, "write-as-mary-jo")
        self.assertEqual(hits, ["skills/write-as-mary-jo/SKILL.md:1: Mary"])
        # No configured voice skill: no exemption anywhere.
        hits = L.private_token_hits(self.repo, ["skills/write-as-pat/SKILL.md"], ["Pat"])
        self.assertEqual(hits, ["skills/write-as-pat/SKILL.md:1: ZZ-4242", "skills/write-as-pat/SKILL.md:1: Pat"])

    def test_voice_skill_comes_from_the_writing_voice_config(self):
        self.assertIsNone(L.voice_skill(self.home))
        self.write(self.home / ".claude/config/writing-voice.md", "# Writing voice config\n\n### Writing voice (`write-as-pat` skill)\n- x\n")
        self.assertEqual(L.voice_skill(self.home), "write-as-pat")
        self.write(self.home / ".claude/config/writing-voice.md", "# Writing voice config\n- nothing named\n")
        self.assertIsNone(L.voice_skill(self.home))

    def test_canonical_copies(self):
        canon = {"### Merge rule": "skills/home/SKILL.md"}
        self.write(self.repo / "skills/home/SKILL.md", "### Merge rule\n- a\n")
        self.write(self.repo / "skills/copy/SKILL.md", "### Merge rule\n- a\n")
        self.write(self.repo / "skills/pointer/SKILL.md", "Follow the home skill's Merge rule.\n")
        files = ["skills/home/SKILL.md", "skills/copy/SKILL.md", "skills/pointer/SKILL.md"]
        self.assertEqual(L.canonical_copy_hits(self.repo, files, canon),
                         ["skills/copy/SKILL.md: holds a copy of `### Merge rule` (home: skills/home/SKILL.md)"])

    def test_real_canonical_homes_hold_their_rule_once(self):
        for phrase, home in L.CANONICAL.items():
            text = (REPO / home).read_text()
            self.assertTrue(any(ln.strip().lstrip("-* ").startswith(phrase) for ln in text.splitlines()), (phrase, home))
        self.write(self.repo / "skills/board/start.md", "- Ship-it standing yes: on when the review is clean\n")
        self.write(self.repo / "skills/other/SKILL.md", "### Overnight\nstop all\n")
        hits = L.canonical_copy_hits(self.repo, ["skills/board/start.md", "skills/other/SKILL.md"])
        self.assertEqual(hits, ["skills/board/start.md: holds a copy of `Ship-it standing yes:` (home: config/board.example.md)",
                                "skills/other/SKILL.md: holds a copy of `### Overnight` (home: skills/watch/SKILL.md)"])

    def test_dated_log(self):
        dated = self.write(self.root / "dated.md", "".join(f"- 2026-12-{d:02d}: rule {d}\n" for d in range(1, 9)) + "- a\n- b\n")
        clean = self.write(self.root / "clean.md", "".join(f"- rule {d}\n" for d in range(12)) + "- (2026-12-01) one\n")
        short = self.write(self.root / "short.md", "- 2026-12-01: one\n")
        hits = L.dated_log_hits([("dated", dated), ("clean", clean), ("short", short)], 0.3)
        self.assertEqual(hits, ["dated: 8 of 10 lines start with a date"])


class MemoryChecks(Tmp):
    def setUp(self):
        super().setUp()
        self.mem = self.home / ".claude/projects/p/memory"
        self.write(self.mem / "a.md", "See [[b]] and [[gone]].\n")
        self.write(self.mem / "b.md", "x\n")
        self.write(self.mem / "loose.md", "x\n")
        self.write(self.mem / "MEMORY.md", "- [A](a.md) - a\n- [B](b.md) - b\n- [Missing](missing.md) - " + "y" * 60 + "\n")

    def test_index_links_and_sizes(self):
        fails, warns, _ = L.memory_hits(self.mem, 50, 100)
        self.assertEqual(sorted(f.split(": ", 1)[1] for f in fails), ["[[gone]] points at nothing", "index line points at missing missing.md"])
        self.assertTrue(any("no index line" in w and "loose.md" in w for w in warns))
        self.assertTrue(any("characters (limit 50)" in w for w in warns))
        self.assertTrue(any("bytes (budget 100)" in w for w in warns))

    def test_clean_folder_is_quiet(self):
        (self.mem / "loose.md").unlink()
        self.write(self.mem / "a.md", "See [[b]].\n")
        self.write(self.mem / "MEMORY.md", "- [A](a.md)\n- [B](b.md)\n")
        self.assertEqual(L.memory_hits(self.mem, 350, 25000), ([], [], []))

    def test_links_match_frontmatter_names_and_spellings(self):
        self.write(self.mem / "b.md", "---\nname: the-b-memory\ndescription: x\n---\nbody\n")
        self.write(self.mem / "under_score.md", "x\n")
        self.write(self.mem / "a.md", "[[the-b-memory]] [[the_b_memory]] [[b]] [[b.md]] [[under-score]] [[under_score]]\n")
        fails, _, archived = L.memory_hits(self.mem, 350, 25000)
        self.assertEqual([f.split(": ", 1)[1] for f in fails], ["index line points at missing missing.md"])
        self.assertEqual(archived, [])

    def test_name_outside_the_frontmatter_is_not_a_link_target(self):
        self.write(self.mem / "b.md", "---\ndescription: x\n---\nname: body-name\n")
        self.write(self.mem / "a.md", "See [[body-name]].\n")
        fails, _, _ = L.memory_hits(self.mem, 350, 25000)
        self.assertIn("[[body-name]] points at nothing", [f.split(": ", 1)[1] for f in fails])

    def test_path_style_links(self):
        self.write(self.mem / "archive/old.md", "x\n")
        self.write(self.mem / "a.md", "[[./b.md]] [[archive/old]] [[archive/old.md]] [[archive/nothing]]\n")
        fails, _, archived = L.memory_hits(self.mem, 350, 25000)
        self.assertEqual(sorted(f.split(": ", 1)[1] for f in fails),
                         ["[[archive/nothing]] points at nothing", "index line points at missing missing.md"])
        self.assertEqual([a.split(": ", 1)[1] for a in archived], ["[[archive/old]] is archived", "[[archive/old.md]] is archived"])

    def test_archived_target_is_its_own_quieter_result(self):
        self.write(self.mem / "archive/old.md", "---\nname: old-memory\n---\nx\n")
        self.write(self.mem / "a.md", "See [[old-memory]], [[old]] and [[gone]].\n")
        fails, _, archived = L.memory_hits(self.mem, 350, 25000)
        self.assertEqual(sorted(f.split(": ", 1)[1] for f in fails), ["[[gone]] points at nothing", "index line points at missing missing.md"])
        self.assertEqual([a.split(": ", 1)[1] for a in archived], ["[[old-memory]] is archived", "[[old]] is archived"])


    def test_links_in_code_are_placeholders(self):
        self.write(self.mem / "a.md", "Fill `[[Licence Number]]` here.\n```\nname: [[Placeholder]]\n```\nSee [[b]] and [[gone]].\n")
        fails, _, _ = L.memory_hits(self.mem, 350, 25000)
        self.assertEqual(sorted(f.split(": ", 1)[1] for f in fails), ["[[gone]] points at nothing", "index line points at missing missing.md"])


class InstallChecks(Tmp):
    def test_drift_copy_link_and_local_items(self):
        self.write(self.repo / "skills/linked/SKILL.md", "x\n")
        self.write(self.repo / "skills/copied/SKILL.md", "x\n")
        self.write(self.repo / "skills/edited/SKILL.md", "x\n")
        skills = self.home / ".claude/skills"
        skills.mkdir(parents=True)
        (skills / "linked").symlink_to(self.repo / "skills/linked")
        self.write(skills / "copied/SKILL.md", "x\n")
        self.write(skills / "edited/SKILL.md", "x changed\n")
        self.write(skills / "mine/SKILL.md", "local\n")
        self.write(skills / "declared/SKILL.md", "local\n")
        fails, warns = L.install_item_hits(self.home, self.repo, {"declared"})
        self.assertEqual(len(fails), 1)
        self.assertIn("edited: drift", fails[0])
        self.assertEqual(len(warns), 2)
        self.assertTrue(any("copied: a copy" in w for w in warns))
        self.assertTrue(any("mine: local skill not declared" in w for w in warns))

    def test_local_rules_parse(self):
        self.write(self.home / ".claude/config/local-rules.md",
                   "### Local rules\n- my-skill: addition, a personal helper. Why: home use\n- `pr`: override, no draft PRs. Why: solo repo\n"
                   "- <!-- FILL IN: name -->: x\n### Lint\n- Session budget: 50000\n- Dated share: 0.5\n- Private names: Acme, Pat Doe\n")
        declared, limits, private = L.read_local_rules(self.home)
        self.assertEqual(declared, {"my-skill", "pr"})
        self.assertEqual((limits["Session budget"], limits["Dated share"]), (50000, 0.5))
        self.assertEqual(private, ["Acme", "Pat Doe"])

    def test_session_load(self):
        self.write(self.home / ".claude/CLAUDE.md", "a" * 100)
        self.write(self.home / ".claude/projects/p/memory/MEMORY.md", "b" * 40)
        self.write(self.home / ".claude/projects/q/memory/MEMORY.md", "b" * 70)
        self.write(self.home / ".claude/output-styles/brief.md", "---\nname: Brief\n---\n" + "c" * 10)
        self.write(self.home / ".claude/settings.json", json.dumps({"outputStyle": "Brief"}))
        load = L.session_load(self.home)
        self.assertEqual(sum(load.values()), 100 + 70 + 30)
        self.assertIn("output style Brief", load)


class AuditDue(Tmp):
    def test_due_without_state_and_when_old(self):
        self.assertEqual(L.audit_due(self.home, None, L.LIMITS, date(2027, 1, 1)), (True, "no full audit on record"))
        L.record(self.home, "full", {"STALE": 2}, date(2026, 11, 1))
        due, why = L.audit_due(self.home, None, L.LIMITS, date(2027, 1, 1))
        self.assertTrue(due)
        self.assertIn("days ago", why)

    def test_not_due_soon_after_but_due_after_many_changes(self):
        L.record(self.home, "full", {}, date.today())
        self.assertFalse(L.audit_due(self.home, None, L.LIMITS)[0])
        limits = dict(L.LIMITS, **{"Audit after changes": 1})
        future = time.time() + 86400
        for n in range(2):
            f = self.write(self.home / f".claude/config/r{n}.md", "x\n")
            os.utime(f, (future, future))
        due, why = L.audit_due(self.home, None, limits)
        self.assertTrue(due)
        self.assertIn("rule files changed", why)

    def test_same_minute_edits_before_the_mark_do_not_count(self):
        limits = dict(L.LIMITS, **{"Audit after changes": 0})
        f = self.write(self.home / ".claude/config/before.md", "x\n")
        past = time.time() - 30
        os.utime(f, (past, past))  # edited today, just before the audit
        L.mark_audited(self.home)
        self.assertFalse(L.audit_due(self.home, None, limits)[0])
        f = self.write(self.home / ".claude/config/after.md", "x\n")
        later = time.time() + 5
        os.utime(f, (later, later))  # an edit after the mark counts
        due, why = L.audit_due(self.home, None, limits)
        self.assertTrue(due)
        self.assertIn("1 rule files changed", why)

    def test_day_only_state_reads_as_the_end_of_that_day(self):
        self.write(self.home / ".claude/setup-audit/state.json", json.dumps({"last_full": date.today().isoformat()}))
        limits = dict(L.LIMITS, **{"Audit after changes": 0})
        self.write(self.home / ".claude/config/today.md", "x\n")
        self.assertFalse(L.audit_due(self.home, None, limits)[0])

    def test_mark_audited_clears_due_without_a_run(self):
        L.record(self.home, "full", {"STALE": 2}, date(2026, 11, 1))
        self.assertTrue(L.audit_due(self.home, None, L.LIMITS)[0])
        self.assertEqual(L.mark_audited(self.home), f"Marked a full setup audit done on {date.today().isoformat()}.")
        self.assertFalse(L.audit_due(self.home, None, L.LIMITS)[0])
        state = json.loads((self.home / ".claude/setup-audit/state.json").read_text())
        self.assertEqual(len(state["runs"]), 1)

    def test_record_reports_the_trend(self):
        self.assertEqual(L.record(self.home, "full", {"STALE": 3, "GAP": 2}, date(2026, 12, 1)), "Recorded the first full run.")
        self.assertEqual(L.record(self.home, "full", {"STALE": 1}, date(2026, 12, 30)), "Recorded. Findings 5 on 2026-12-01 -> 1 now.")
        state = json.loads((self.home / ".claude/setup-audit/state.json").read_text())
        self.assertEqual(state["last_full"], "2026-12-30")


class Cli(Tmp):
    def setUp(self):
        super().setUp()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = L.main(list(argv))
        return rc, out.getvalue()

    def test_install_failure_exits_1_and_json(self):
        self.write(self.home / ".claude/projects/p/memory/MEMORY.md", "- [A](gone.md)\n")
        rc, out = self.main("--home", str(self.home), "--repo", str(self.repo), "--json")
        self.assertEqual(rc, 1)
        data = json.loads(out)
        self.assertTrue(data["summary"].startswith("setup-lint: fail (memory 1)"))
        self.assertTrue(data["audit_due"])

    def test_repo_without_git_fails_loudly(self):
        rc, out = self.main("--home", str(self.home), "--repo", str(self.root), "--summary")
        self.assertEqual(rc, 1)
        self.assertIn("repo-listing 1", out)

    def test_mark_audited_mode(self):
        rc, out = self.main("mark-audited", "--home", str(self.home))
        self.assertEqual(rc, 0)
        self.assertIn("Marked a full setup audit done", out)

    def test_summary_mode_prints_two_lines(self):
        rc, out = self.main("--home", str(self.home), "--repo", str(self.repo), "--summary")
        self.assertEqual(rc, 0)
        self.assertEqual(out.splitlines(), ["setup-lint: pass", "Setup audit: due (no full audit on record)"])


class RealRepo(unittest.TestCase):
    """The repo-only checks pass on the repo as it stands (the hygiene test covers dashes, paths and sections)."""

    def test_repo_only_passes(self):
        out = L.run_checks(REPO, Path(tempfile.gettempdir()), repo_only=True)
        failing = {k: v["hits"] for k, v in out["checks"].items() if v["level"] == "fail" and v["hits"]}
        self.assertEqual(failing, {})


if __name__ == "__main__":
    unittest.main()
