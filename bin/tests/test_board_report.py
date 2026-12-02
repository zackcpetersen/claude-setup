"""Tests for bin/board-report, in a temp BOARD_REPORTS_DIR only. Run: python3 -m unittest bin.tests.test_board_report"""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "board-report"

REPORT_A = """# Tracker report

## Table A
| Key | Status |
|---|---|
| ABC-101 | In Progress |
| ABC-102 | Review |

## Things that look off
- ABC-103 is overdue (see #42), encoding UTF-8 is fine
**Waiting on others**
- thread 1796068579.026059 quiet since Monday
- message id 19a2b3c4d5e6f708 from a sender
- commit 0123456789abcdef is not a mail id
"""

REPORT_B = """# Tracker report

## Table A
| Key | Status |
|---|---|
| ABC-101 | In Progress |

## Things that look off
- ABC-103 is overdue (see PR 42)
- ABC-200 is new
**Waiting on others**
- thread 1796068579.026059 quiet since Monday
- message id 19a2b3c4d5e6f708 from a sender
"""


class BoardReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "reports"
        self.env = {**os.environ, "BOARD_REPORTS_DIR": str(self.dir)}

    def run_cli(self, *args, stdin=b""):
        p = subprocess.run([sys.executable, str(SCRIPT), *args], input=stdin, env=self.env,
                           capture_output=True)
        return p.returncode, p.stdout.decode(), p.stderr.decode()

    def save(self, name, text, day=None):
        args = ["save", name] + (["--date", day] if day else [])
        return self.run_cli(*args, stdin=text.encode())

    def all_files(self):
        return [p for p in self.dir.rglob("*") if p.is_file()] if self.dir.exists() else []

    def test_save_writes_file_and_prints_path(self):
        code, out, _ = self.save("tracker", "hello\n")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("saved "))
        path = Path(out.split()[1])
        self.assertEqual(path.read_text(), "hello\n")
        self.assertEqual(out.split()[2], "6")
        self.assertRegex(path.name, r"^tracker-\d{8}T\d{6}Z\.md$")

    def test_same_second_saves_never_overwrite(self):
        paths = [Path(self.save("tracker", f"report {i}")[1].split()[1]) for i in range(3)]
        self.assertEqual(len(set(paths)), 3)
        self.assertEqual([p.read_text() for p in paths], ["report 0", "report 1", "report 2"])
        code, out, _ = self.run_cli("latest", "tracker")
        self.assertEqual(Path(out.strip()).read_text(), "report 2")

    def test_bold_lead_lines_are_sections_and_keep_their_keys(self):
        a = Path(self.tmp.name) / "a.md"
        b = Path(self.tmp.name) / "b.md"
        a.write_text("**Table A: open tickets** (all Medium)\n- ABC-11 x\n**Unread notifications:** ABC-99 seen\n")
        b.write_text("nothing\n")
        _, out, _ = self.run_cli("compare", str(a), str(b), "--must", "Nothing")
        self.assertIn("missing ABC-11 Table A: open tickets", out)
        self.assertIn("missing ABC-99 Unread notifications", out)

    def test_bad_names_are_refused(self):
        for bad in ("Tracker", "../x", "a b", "a" * 41, "x.md"):
            code, _, err = self.save(bad, "hello")
            self.assertEqual(code, 2, bad)
            self.assertIn("name must match", err)
        self.assertEqual(self.all_files(), [])

    def test_empty_and_oversize_input_refused(self):
        self.assertEqual(self.save("tracker", "")[0], 2)
        self.assertEqual(self.save("tracker", "  \n\n")[0], 2)
        self.assertEqual(self.save("tracker", "x" * (256 * 1024 + 1))[0], 2)
        self.assertEqual(self.save("tracker", "x" * (256 * 1024))[0], 0)

    def test_bad_date_refused(self):
        self.assertEqual(self.save("tracker", "x", day="2026-13-01")[0], 2)
        self.assertEqual(self.save("tracker", "x", day="12-02")[0], 2)

    def test_write_is_atomic_no_temp_file_left(self):
        self.save("tracker", "one")
        self.save("slack", "two")
        names = [p.name for p in self.all_files()]
        self.assertEqual(len(names), 2)
        self.assertFalse([n for n in names if n.startswith(".tmp-")])

    def test_latest_with_and_without_before_today(self):
        old = (date.today() - timedelta(days=3)).isoformat()
        older = (date.today() - timedelta(days=5)).isoformat()
        self.save("tracker", "older", day=older)
        self.save("tracker", "old", day=old)
        self.save("tracker", "today")
        self.save("slack", "other")
        code, out, _ = self.run_cli("latest", "tracker")
        self.assertEqual(code, 0)
        self.assertEqual(Path(out.strip()).read_text(), "today")
        code, out, _ = self.run_cli("latest", "tracker", "--before-today")
        self.assertEqual(code, 0)
        self.assertEqual(Path(out.strip()).parent.name, old)

    def test_latest_with_no_file_exits_1(self):
        self.assertEqual(self.run_cli("latest", "tracker")[0], 1)
        self.save("tracker", "today")
        self.assertEqual(self.run_cli("latest", "tracker", "--before-today")[0], 1)
        self.assertEqual(self.run_cli("latest", "Bad Name")[0], 2)

    def test_compare_reports_missing_key_with_section(self):
        a = Path(self.tmp.name) / "a.md"
        b = Path(self.tmp.name) / "b.md"
        a.write_text(REPORT_A)
        b.write_text(REPORT_B)
        code, out, _ = self.run_cli("compare", str(a), str(b), "--must", "Nothing")
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertIn("missing ABC-102 Table A", lines)
        self.assertIn("extra ABC-200 Things that look off", lines)
        self.assertEqual(lines[-2], "summary must_missing=0 other_missing=1 extra=1 keys=6 must_keys=0")
        self.assertNotIn("UTF-8", out)
        self.assertNotIn("0123456789abcdef", out)  # a sha on a line naming no thread or message

    def test_missing_key_is_listed_under_every_section(self):
        a = Path(self.tmp.name) / "a.md"
        b = Path(self.tmp.name) / "b.md"
        a.write_text("## Table A\n- ABC-11 open\n## Activity since 2026-12-01\n- ABC-11 commented\n")
        b.write_text("nothing\n")
        _, out, _ = self.run_cli("compare", str(a), str(b), "--must", "Nothing")
        lines = out.strip().splitlines()
        self.assertIn("missing ABC-11 Table A", lines)
        self.assertIn("missing ABC-11 Activity since 2026-12-01", lines)
        self.assertIn("summary must_missing=0 other_missing=1 extra=0 keys=1 must_keys=0", lines)

    def test_compare_by_name_uses_latest(self):
        self.save("tracker", REPORT_A)
        self.save("tracker-old", REPORT_A)
        code, out, _ = self.run_cli("compare", "tracker", "tracker-old")
        self.assertEqual(code, 0)
        self.assertIn("summary must_missing=0 other_missing=0 extra=0", out)
        self.assertIn("verdict pass", out)
        self.assertEqual(self.run_cli("compare", "tracker", "nothing-here")[0], 2)

    def write(self, name, text):
        p = Path(self.tmp.name) / name
        p.write_text(text)
        return str(p)

    def test_key_that_moves_out_of_a_must_have_section_is_missing(self):
        a = self.write("tracker-a.md", "**Table A: open tickets**\n- ABC-100 x\n**Things that look off**\n- ABC-100 stale\n")
        b = self.write("tracker-b.md", "**Table A: open tickets**\n- ABC-100 x\n**Dates**\n- ABC-100 due\n")
        _, out, _ = self.run_cli("compare", a, b)
        self.assertIn("missing ABC-100 Things that look off [must]", out)
        self.assertNotIn("missing ABC-100 Table A", out)
        self.assertIn("must_missing=1", out)
        self.assertIn("verdict fail", out)

    def test_unknown_report_kind_is_refused_without_must(self):
        a = self.write("notes-a.md", "**Table A**\n- ABC-11\n")
        b = self.write("notes-b.md", "**Table A**\n- ABC-11\n")
        code, _, err = self.run_cli("compare", a, b)
        self.assertEqual(code, 2)
        self.assertIn("unknown report kind 'notes'", err)
        code, out, _ = self.run_cli("compare", a, b, "--must", "Table A")
        self.assertEqual(code, 0)
        self.assertIn("verdict pass", out)

    def test_bold_note_inside_a_must_have_section_does_not_end_it(self):
        a = self.write("tracker-a.md", "**Stale snapshots** (ages in business days)\n- ABC-11 claim\n"
                                       "**Note:** ages are rough\n- ABC-12 claim\n**Closed this week**\n- ABC-13 done\n")
        b = self.write("tracker-b.md", "**Stale snapshots**\n- ABC-11 claim\n**Closed this week**\n- ABC-12 done\n- ABC-13 done\n")
        _, out, _ = self.run_cli("compare", a, b)
        self.assertIn("missing ABC-12 Stale snapshots [must]", out)
        self.assertIn("must_missing=1 ", out)
        self.assertIn("verdict fail", out)

    def test_files_outside_day_folders_warn(self):
        a = self.write("tracker-a.md", "**Table A**\n- ABC-11\n")
        code, out, err = self.run_cli("compare", a, a)
        self.assertEqual(code, 0)
        self.assertIn("warning: a report is not in a day folder", err)

    def test_same_day_check_applies_outside_the_reports_folder(self):
        root = Path(self.tmp.name) / "elsewhere"
        (root / "2026-11-30").mkdir(parents=True)
        (root / "2026-12-01").mkdir(parents=True)
        (root / "2026-11-30" / "tracker.md").write_text("**Table A**\n- ABC-11\n")
        (root / "2026-12-01" / "tracker-trial.md").write_text("**Table A**\n- ABC-11\n")
        code, _, err = self.run_cli("compare", str(root / "2026-11-30" / "tracker.md"), str(root / "2026-12-01" / "tracker-trial.md"))
        self.assertEqual(code, 2)
        self.assertIn("different days", err)

    def test_two_keyless_reports_are_a_skip_not_a_pass(self):
        a = self.write("email-a.md", "**Waiting on user**\n- nothing today\n")
        b = self.write("email-b.md", "**Waiting on user**\n- nothing today\n")
        _, out, _ = self.run_cli("compare", a, b)
        self.assertIn("must_keys=0", out)
        self.assertIn("verdict skip", out)
        self.assertNotIn("verdict pass", out)

    def test_other_section_misses_over_two_fail(self):
        a = self.write("tracker-a.md", "**Epic rollups**\n- ABC-11 ABC-12 ABC-13\n**Table A**\n- ABC-14\n")
        b = self.write("tracker-b.md", "**Table A**\n- ABC-14\n")
        _, out, _ = self.run_cli("compare", a, b)
        self.assertIn("other_missing=3", out)
        self.assertIn("verdict fail", out)

    @unittest.skipUnless(os.environ.get("BOARD_REPORT_BASELINE_DIR"), "set BOARD_REPORT_BASELINE_DIR to a folder with a real tracker.md")
    def test_deleting_a_section_from_a_real_tracker_report_reports_its_tickets(self):
        text = (Path(os.environ["BOARD_REPORT_BASELINE_DIR"]) / "tracker.md").read_text()
        lines = text.splitlines(keepends=True)
        start = next(i for i, ln in enumerate(lines) if ln.startswith("**Stale snapshots"))
        end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith("**"))
        section_text = "".join(lines[start:end])
        keys = {k for k in re.findall(r"\b[A-Z][A-Z0-9]{1,9}-\d{2,}\b", section_text)}
        self.assertTrue(keys)
        full = self.write("tracker-full.md", text)
        cut = self.write("tracker-cut.md", "".join(lines[:start] + lines[end:]))
        _, out, _ = self.run_cli("compare", full, cut)
        for k in keys:
            self.assertRegex(out, rf"missing {re.escape(k)} Stale snapshots.* \[must\]")
        self.assertIn(f"must_missing={len(keys)} ", out)
        self.assertIn("verdict fail", out)

    def test_trial_file_from_another_day_is_refused(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        old_trial = Path(self.save("tracker-trial", REPORT_A, day=yesterday)[1].split()[1])
        today_main = Path(self.save("tracker", REPORT_A)[1].split()[1])
        code, _, err = self.run_cli("compare", str(today_main), str(old_trial))
        self.assertEqual(code, 2)
        self.assertIn("different days", err)
        self.assertEqual(self.run_cli("compare", "tracker", "tracker-trial")[0], 2)  # names mean today's only

    def test_latest_max_age_days(self):
        self.save("tracker", "old", day=(date.today() - timedelta(days=10)).isoformat())
        self.assertEqual(self.run_cli("latest", "tracker", "--before-today", "--max-age-days", "4")[0], 1)
        self.save("tracker", "recent", day=(date.today() - timedelta(days=3)).isoformat())
        code, out, _ = self.run_cli("latest", "tracker", "--before-today", "--max-age-days", "4")
        self.assertEqual((code, Path(out.strip()).read_text()), (0, "recent"))

    def test_prune_keeps_today_and_recent(self):
        today = date.today()
        for days in (0, 13, 14, 30):
            self.save("tracker", "x", day=(today - timedelta(days=days)).isoformat())
        code, out, _ = self.run_cli("prune", "--keep-days", "14")
        self.assertEqual(code, 0)
        left = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(left, sorted([(today - timedelta(days=13)).isoformat(), today.isoformat()]))
        self.assertIn("pruned 2 day folders", out)

    def test_prune_leaves_non_day_folders_and_files_alone(self):
        self.save("tracker", "x", day=(date.today() - timedelta(days=30)).isoformat())
        (self.dir / "notes").mkdir()
        (self.dir / "trial-log.md").write_text("log\n")
        self.run_cli("prune", "--keep-days", "14")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["notes", "trial-log.md"])


if __name__ == "__main__":
    unittest.main()
