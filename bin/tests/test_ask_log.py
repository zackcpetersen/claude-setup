"""Tests for bin/ask-log, in a temp ASK_LOG only. Run: python3 -m unittest bin/tests/test_ask_log.py"""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent.parent
_loader = importlib.machinery.SourceFileLoader("ask_log", str(BIN / "ask-log"))
_spec = importlib.util.spec_from_loader("ask_log", _loader)
A = importlib.util.module_from_spec(_spec)
_loader.exec_module(A)


class AskLogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "sub" / "ask-log.jsonl"
        env = mock.patch.dict(os.environ, {"ASK_LOG": str(self.path)})
        env.start()
        self.addCleanup(env.stop)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = A.main(list(args))
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def ask(self, category, chosen, recommended="Fix now"):
        code, out, err = self.run_cli("add", "--category", category, "--question", f"{category}?",
                                      "--recommended", recommended, "--chosen", chosen)
        self.assertEqual(code, 0, err)
        return out

    def report(self, *extra):
        code, out, err = self.run_cli("report", "--json", *extra)
        self.assertEqual(code, 0, err)
        return {r["category"]: r for r in json.loads(out)}

    def test_add_writes_one_line_and_marks_recommended(self):
        self.assertEqual(self.ask("review-finding", "Fix now (Recommended)"), "logged review-finding recommended\n")
        self.assertEqual(self.ask("review-finding", "Defer"), "logged review-finding other\n")
        lines = [json.loads(x) for x in self.path.read_text().splitlines()]
        self.assertEqual([x["outcome"] for x in lines], ["recommended", "other"])
        self.assertEqual(lines[0]["recommended"], "Fix now")

    def test_chosen_literal_recommended_counts(self):
        self.assertIn("recommended", self.ask("wording", "recommended"))

    def test_unknown_category_and_multiline_rejected(self):
        code, _, err = self.run_cli("add", "--category", "misc", "--question", "q", "--recommended", "a", "--chosen", "a")
        self.assertEqual(code, 2)
        self.assertIn("unknown category", err)
        code, _, _ = self.run_cli("add", "--category", "wording", "--question", "a\nb", "--recommended", "a", "--chosen", "a")
        self.assertEqual(code, 2)
        self.assertFalse(self.path.exists())

    def test_three_in_a_row_proposes(self):
        for _ in range(3):
            self.ask("test-approach", "Fix now")
        self.assertEqual(self.report()["test-approach"]["verdict"], "propose")
        _, out, _ = self.run_cli("report")
        self.assertTrue(out.startswith("PROPOSE test-approach: 3 recommended in a row"))

    def test_other_answer_resets_the_run(self):
        for chosen in ("Fix now", "Fix now", "Defer", "Fix now", "Fix now"):
            self.ask("review-finding", chosen)
        row = self.report()["review-finding"]
        self.assertEqual((row["run"], row["recommended"], row["asks"], row["verdict"]), (2, 4, 5, "watch"))

    def test_streak_option(self):
        self.ask("cleanup", "Fix now")
        self.assertEqual(self.report("--streak", "1")["cleanup"]["verdict"], "propose")
        self.assertEqual(self.run_cli("report", "--streak", "0")[0], 2)

    def test_user_only_categories_never_proposed(self):
        for _ in range(5):
            self.ask("prod-run", "Fix now")
            self.ask("scope", "Fix now")
            self.ask("access", "Fix now")
        rows = self.report()
        self.assertEqual(rows["access"]["verdict"], "keep-asking")
        self.assertEqual(rows["prod-run"]["verdict"], "keep-asking")
        self.assertEqual(rows["scope"]["verdict"], "keep-asking")

    def test_adopted_stops_proposals(self):
        for _ in range(3):
            self.ask("wording", "Fix now")
        self.assertEqual(self.run_cli("decide", "--category", "wording", "--status", "adopted")[0], 0)
        for _ in range(4):
            self.ask("wording", "Fix now")
        self.assertEqual(self.report()["wording"]["verdict"], "adopted")

    def test_declined_restarts_the_count(self):
        for _ in range(3):
            self.ask("design-choice", "Fix now")
        self.run_cli("decide", "--category", "design-choice", "--status", "declined", "--note", "want to see these")
        self.ask("design-choice", "Fix now")
        self.assertEqual(self.report()["design-choice"]["verdict"], "watch")
        self.ask("design-choice", "Fix now")
        self.ask("design-choice", "Fix now")
        self.assertEqual(self.report()["design-choice"]["verdict"], "propose")

    def test_empty_log_and_bad_lines(self):
        _, out, _ = self.run_cli("report")
        self.assertEqual(out, "no asks logged\n")
        self.path.parent.mkdir(parents=True)
        self.path.write_text('not json\n{"category": "nope"}\n')
        code, out, err = self.run_cli("report")
        self.assertEqual((code, out), (0, "no asks logged\n"))
        self.assertIn("does not parse", err)

    def test_failed_write_and_unreadable_log_exit_1(self):
        self.path.parent.mkdir(parents=True)
        self.path.mkdir()  # a folder where the file should be
        code, _, err = self.run_cli("add", "--category", "wording", "--question", "q", "--recommended", "a", "--chosen", "a")
        self.assertEqual(code, 1)
        self.assertIn("not logged", err)
        self.assertEqual(self.run_cli("report")[0], 1)

    def test_limits_and_bad_decide(self):
        code, _, err = self.run_cli("add", "--category", "wording", "--question", "x" * 301, "--recommended", "a", "--chosen", "a")
        self.assertEqual(code, 2)
        self.assertIn("300", err)
        self.assertEqual(self.run_cli("decide", "--category", "misc", "--status", "adopted")[0], 2)

    def test_declined_then_adopted(self):
        for _ in range(3):
            self.ask("cleanup", "Fix now")
        self.run_cli("decide", "--category", "cleanup", "--status", "declined")
        self.run_cli("decide", "--category", "cleanup", "--status", "adopted")
        self.assertEqual(self.report()["cleanup"]["verdict"], "adopted")

    def test_categories_lists_user_only(self):
        _, out, _ = self.run_cli("categories")
        self.assertIn("prod-run: a production run, re-run or data fix (always asked)", out)
        self.assertIn("review-finding: fix, defer or dismiss a review finding\n", out)


if __name__ == "__main__":
    unittest.main()
