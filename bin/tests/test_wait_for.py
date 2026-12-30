"""Tests for bin/wait-for. Run: python3 -m pytest bin/tests/test_wait_for.py"""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

BIN = Path(__file__).resolve().parent.parent
_loader = importlib.machinery.SourceFileLoader("wait_for", str(BIN / "wait-for"))
_spec = importlib.util.spec_from_loader("wait_for", _loader)
W = importlib.util.module_from_spec(_spec)
_loader.exec_module(W)

CFG_MD = """# Machine config

### Watches (`watch` skill)
<!-- FILL IN: values for the watch skill. -->
- Time zone: America/Denver
- Business hours: 08:00-18:00
- Connectors: slack mcp__slack__
- Dagster: https://example.invalid/graphql, env file {tmp}/.env, token var DAGSTER_TOKEN
- Deploy rules: <!-- one line per repo -->
  - acme/app: branch prod
  - acme/web: workflow deploy on main
  - acme/lib: release-tag

### Finalize PR (`/pr`)
- Not: part of the section
"""

H1, H2 = "a" * 40, "b" * 40
OK = {"status": "COMPLETED", "conclusion": "SUCCESS", "name": "build"}
BAD = {"status": "COMPLETED", "conclusion": "FAILURE", "name": "lint"}
PENDING = {"status": "IN_PROGRESS", "conclusion": None, "name": "slow"}


def view(**kw):
    base = {"state": "OPEN", "headRefOid": H1, "reviewDecision": "APPROVED", "statusCheckRollup": [OK],
            "mergeStateStatus": "CLEAN", "mergeCommit": None}
    base.update(kw)
    return base


def fake_cmd(table):
    """run_cmd stand-in: the first table key found in the joined args picks the output."""
    calls = []

    def run(args):
        calls.append(list(args))
        joined = " ".join(args)
        for key, out in table.items():
            if key in joined:
                if isinstance(out, Exception):
                    raise out
                return out if isinstance(out, str) else json.dumps(out)
        raise AssertionError(f"unexpected command {args}")

    return run, calls


class Base(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)
        self.cfg_path = self.tmp / "CLAUDE.md"
        self.cfg_path.write_text(CFG_MD.format(tmp=self.tmp))
        self.cfg = W.load_config(self.cfg_path)
        self.now = 0.0
        self.sleeps = []

        def sleep(s):
            self.sleeps.append(s)
            self.now += s

        for target, repl in (("SLEEP", sleep), ("CLOCK", lambda: self.now)):
            p = mock.patch.object(W, target, repl)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ)
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("DAGSTER_TOKEN", None)

    def main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = W.main([*argv, "--config", str(self.cfg_path)])
            except SystemExit as e:  # argparse usage errors
                rc = e.code
        return rc, out.getvalue().strip(), err.getvalue()

    def run_with(self, table, *argv):
        run, calls = fake_cmd(table)
        with mock.patch.object(W, "run_cmd", side_effect=run):
            result = self.main(*argv)
        return result + (calls,)


class StandingMergeTests(Base):
    """`wait-for pr --standing`: the facts the watch skill's standing merge rule reads, failing closed."""

    def setUp(self):
        super().setUp()
        self.cfg_path.write_text(CFG_MD.format(tmp=self.tmp).replace(
            "- Connectors: slack mcp__slack__",
            '- Connectors: slack mcp__slack__\n- Merge standing yes: on <!-- note -->\n- Risk signal: label risky, label risk: medium, safe label risk: low, template "Risk: High", safe template "Risk: Low"'))

    def run_standing(self, v=None, author="me", me="me", reviews=None, labels=(), body="", checks=None, raw_reviews=None,
                     threads=(), total=None, raw_threads=None, comments="", inline=""):
        reviews = [("rev", "User", "APPROVED", H1)] if reviews is None else reviews
        nodes = [{"isResolved": r} for r in threads]
        gql = {"data": {"repository": {"pullRequest": {"reviewThreads": {
            "totalCount": len(nodes) if total is None else total, "nodes": nodes}}}}}
        table = {
            "api graphql": raw_threads if raw_threads is not None else gql,
            "author,labels,body": {"author": {"login": author}, "labels": [{"name": n} for n in labels], "body": body},
            "api user": me + "\n",
            "issues/7/comments": comments,
            "pulls/7/comments": inline,
            "/reviews": raw_reviews if raw_reviews is not None else "\n".join("\t".join(r) for r in reviews) + "\n",
            "pr view": v or view(),
        }
        if checks is not None:
            table["pr checks"] = checks
        rc, out, err, calls = self.run_with(table, "pr", "acme/app", "7", "--standing")
        self.assertEqual(rc, 0, err)
        return out

    def test_human_approval_on_head_with_low_risk_line(self):
        self.assertEqual(self.run_standing(body="## Risk\n- Risk: Low"), f"READY 7 {H1} approved standing=ok risk=low")

    def test_no_signal_means_none(self):
        self.assertEqual(self.run_standing(), f"READY 7 {H1} approved standing=ok risk=none")
        # a risk line worded some other way is not a positive low signal
        self.assertTrue(self.run_standing(body="Risk: Medium").endswith("risk=none"))

    def test_risk_label_and_line_mean_high(self):
        self.assertTrue(self.run_standing(labels=["Risky"]).endswith("standing=ok risk=high"))
        self.assertTrue(self.run_standing(body="**Risk: high** - touches prod data").endswith("risk=high"))

    def test_safe_label_means_low_and_risk_label_wins(self):
        self.assertTrue(self.run_standing(labels=["risk: low"]).endswith("standing=ok risk=low"))
        self.assertTrue(self.run_standing(labels=["risk: low", "risk: medium"]).endswith("risk=high"))
        self.assertEqual(self.cfg_risk(), (["risky", "risk: medium"], ["risk: low"]))

    def cfg_risk(self):
        c = W.load_config(self.cfg_path)
        return c["risk_labels"], c["safe_labels"]

    def test_bot_approval_does_not_count(self):
        out = self.run_standing(reviews=[("claude", "Bot", "APPROVED", H1)])
        self.assertTrue(out.endswith("standing=no:no-human-approval-on-head"))

    def test_approval_of_an_older_commit_does_not_count(self):
        # an older approval only counts through the sync check, which cannot read anything here, so it fails closed
        out = self.run_standing(reviews=[("rev", "User", "APPROVED", H2), ("rev", "User", "COMMENTED", H1)])
        self.assertTrue(out.endswith("standing=no:sync-check-unreadable"))

    def test_self_approval_and_other_authors(self):
        self.assertTrue(self.run_standing(reviews=[("me", "User", "APPROVED", H1)]).endswith("no-human-approval-on-head"))
        self.assertTrue(self.run_standing(author="someone").endswith("standing=no:not-own-pr"))
        self.assertTrue(self.run_standing(me="").endswith("standing=no:not-own-pr"))

    def test_review_not_required_and_optional_failures(self):
        # no required review in the repo: a human approval of the head still counts, its absence still blocks
        self.assertEqual(self.run_standing(view(reviewDecision="")), f"READY 7 {H1} no-review-required standing=ok risk=none")
        self.assertTrue(self.run_standing(view(reviewDecision=""), reviews=[]).endswith("standing=no:no-human-approval-on-head"))
        v = view(statusCheckRollup=[OK, BAD], mergeStateStatus="UNSTABLE")
        self.assertTrue(self.run_standing(v, checks=[{"name": "build", "bucket": "pass"}]).endswith("standing=no:optional-failed"))

    def test_unreadable_reviews_fail_closed(self):
        out = self.run_standing(raw_reviews=W.subprocess.CalledProcessError(1, "gh"))
        self.assertTrue(out.endswith("standing=no:unreadable"))

    def test_unresolved_review_thread_blocks(self):
        self.assertTrue(self.run_standing(threads=[True, False]).endswith("standing=no:unresolved-threads"))

    def test_approval_with_empty_body_passes_as_before(self):
        rows = [("rev", "User", "APPROVED", H1, "2026-12-01T10:00:00Z", "")]
        self.assertEqual(self.run_standing(reviews=rows), f"READY 7 {H1} approved standing=ok risk=none")

    def look(self, out):
        head, _, data = out.partition(" texts=")
        return head, json.loads(data)

    def test_approval_body_is_reported_for_the_session_to_read(self):
        rows = [("rev", "User", "APPROVED", H1, "2026-12-01T10:00:00Z", "Looks good,\\nbut rename the flag?")]
        head, texts = self.look(self.run_standing(reviews=rows, body="Risk: Low"))
        self.assertEqual(head, f"READY 7 {H1} approved standing=look:approver-text risk=low")
        self.assertEqual(texts, [{"by": "rev", "kind": "approval", "at": "2026-12-01T10:00:00Z",
                                  "text": "Looks good,\nbut rename the flag?"}])

    def test_approver_comments_after_the_approval_are_reported(self):
        rows = [("rev", "User", "APPROVED", H1, "2026-12-01T10:00:00Z", ""),
                ("rev", "User", "COMMENTED", H1, "2026-12-01T11:00:00Z", "One more thing")]
        comments = ("rev\t2026-12-01T09:00:00Z\tbefore the approval\n"
                    "other\t2026-12-01T12:00:00Z\tnot the approver\n"
                    "rev\t2026-12-01T12:00:00Z\tCan you add a test?\n")
        inline = "rev\t2026-12-01T13:00:00Z\tnit: typo\n"
        head, texts = self.look(self.run_standing(reviews=rows, comments=comments, inline=inline))
        self.assertEqual(head, f"READY 7 {H1} approved standing=look:approver-text risk=none")
        self.assertEqual([(t["kind"], t["text"]) for t in texts],
                         [("review", "One more thing"), ("comment", "Can you add a test?"), ("inline", "nit: typo")])

    def test_inline_comments_of_the_approving_review_count_by_review_id(self):
        # drafted before the review was submitted, so only the review id ties them to the approval
        rows = [("rev", "User", "APPROVED", H1, "2026-12-01T10:00:00Z", "", "555")]
        inline = ("rev\t2026-12-01T09:58:00Z\tPlease split this function\t555\n"
                  "rev\t2026-12-01T09:00:00Z\tan older review's comment\t444\n")
        comments = "rev\t2026-12-01T10:00:00Z\tsame second as the approval\t\n"
        head, texts = self.look(self.run_standing(reviews=rows, inline=inline, comments=comments))
        self.assertEqual(head, f"READY 7 {H1} approved standing=look:approver-text risk=none")
        self.assertEqual([(t["kind"], t["text"]) for t in texts],
                         [("inline", "Please split this function"), ("comment", "same second as the approval")])

    def test_unreadable_approver_comments_fail_closed(self):
        out = self.run_standing(comments=W.subprocess.CalledProcessError(1, "gh"))
        self.assertTrue(out.endswith("standing=no:unreadable"))

    def test_resolved_review_threads_pass(self):
        self.assertEqual(self.run_standing(threads=[True, True]), f"READY 7 {H1} approved standing=ok risk=none")

    def test_changes_requested_by_anyone_blocks_until_they_approve(self):
        bot = ("scanner", "Bot", "CHANGES_REQUESTED", H2)
        out = self.run_standing(reviews=[("rev", "User", "APPROVED", H1), bot])
        self.assertTrue(out.endswith("standing=no:changes-requested"))
        later = ("scanner", "Bot", "APPROVED", H1)
        self.assertTrue(self.run_standing(reviews=[("rev", "User", "APPROVED", H1), bot, later]).endswith("standing=ok risk=none"))

    def test_unreadable_or_partial_threads_fail_closed(self):
        self.assertTrue(self.run_standing(raw_threads=W.subprocess.CalledProcessError(1, "gh")).endswith("standing=no:unreadable"))
        self.assertTrue(self.run_standing(raw_threads={"data": None}).endswith("standing=no:unreadable"))
        # a second page of threads is never read: a clean first page with more behind it fails closed
        self.assertTrue(self.run_standing(threads=[True], total=150).endswith("standing=no:unreadable"))
        for threads in ({"totalCount": 1, "nodes": None}, {"totalCount": None, "nodes": []}):
            raw = {"data": {"repository": {"pullRequest": {"reviewThreads": threads}}}}
            self.assertTrue(self.run_standing(raw_threads=raw).endswith("standing=no:unreadable"))

    def test_needs_the_config_line(self):
        self.cfg_path.write_text(CFG_MD.format(tmp=self.tmp))
        rc, out, err, _ = self.run_with({"pr view": view()}, "pr", "acme/app", "7", "--standing")
        self.assertNotEqual(rc, 0)
        self.assertIn("Merge standing yes: on", err + out)

    def test_without_flag_line_is_unchanged(self):
        rc, out, _, calls = self.run_with({"pr view": view()}, "pr", "acme/app", "7")
        self.assertEqual(out, f"READY 7 {H1} approved")
        self.assertEqual(len(calls), 1)


MAIN1, MAIN2, OWN1, MERGE = "c" * 40, "d" * 40, "e" * 40, "f" * 40
DIFF = "diff --git a/x.py b/x.py\nindex 1..2 100644\n--- a/x.py\n+++ b/x.py\n@@ -1,3 +1,3 @@ def f\n ctx\n-old\n+new\n"
DIFF_MOVED = DIFF.replace("@@ -1,3 +1,3 @@ def f\n ctx", "@@ -9,3 +9,3 @@ def g\n other ctx")


class SyncAfterApprovalTests(Base):
    """Standing check when the head moved after a human approval: only a sync with the default branch keeps the yes."""

    def setUp(self):
        super().setUp()
        self.cfg_path.write_text(CFG_MD.format(tmp=self.tmp).replace(
            "- Connectors: slack mcp__slack__",
            '- Connectors: slack mcp__slack__\n- Merge standing yes: on\n- Risk signal: label risky, safe label risk: low'))

    def run_sync(self, after=None, own=None, head_diff=DIFF, labels=("risk: low",), compare_error=None, base_diff=DIFF,
                 threads=(), extra_reviews=""):
        """Approved H1, head H2. `after`: commits from H1 to H2; `own`: commits on the branch, not on main."""
        merge = {"sha": H2, "parents": [{"sha": H1}, {"sha": MAIN2}]}
        after = [{"sha": MAIN1, "parents": []}, {"sha": MAIN2, "parents": [{"sha": MAIN1}]}, merge] if after is None else after
        own = [{"sha": OWN1}, {"sha": H1}, {"sha": H2}] if own is None else own
        table = {
            # review threads, read once another check on the standing path asks for them
            "api graphql": {"data": {"repository": {"pullRequest": {"reviewThreads": {
                "totalCount": len(threads), "nodes": [{"isResolved": r} for r in threads]}}}}},
            f"compare/main...{H1} -H": base_diff,
            f"compare/main...{H2} -H": head_diff,
            f"compare/{H1}...{H2}": compare_error or {"status": "ahead", "total_commits": len(after), "commits": after},
            f"compare/main...{H2}": {"status": "ahead", "total_commits": len(own), "commits": own},
            "baseRefName": "main\n",
            "author,labels,body": {"author": {"login": "me"}, "labels": [{"name": n} for n in labels], "body": ""},
            "api user": "me\n",
            "/comments": "",
            "/reviews": f"rev\tUser\tAPPROVED\t{H1}\n" + extra_reviews,
            "pr view": view(headRefOid=H2),
        }
        rc, out, err, _ = self.run_with(table, "pr", "acme/app", "7", "--standing")
        self.assertEqual(rc, 0, err)
        return out

    def test_identical_diff_passes(self):
        self.assertEqual(self.run_sync(), f"READY 7 {H2} approved standing=ok risk=low synced-after-approval")
        # line numbers and context moved by the default branch do not count as a change
        self.assertTrue(self.run_sync(head_diff=DIFF_MOVED).endswith("standing=ok risk=low synced-after-approval"))

    def test_review_guards_hold_after_sync(self):
        self.assertTrue(self.run_sync(threads=[False]).endswith("standing=no:unresolved-threads"))
        out = self.run_sync(extra_reviews=f"scanner\tBot\tCHANGES_REQUESTED\t{H2}\n")
        self.assertTrue(out.endswith("standing=no:changes-requested"))

    def test_changed_diff_fails(self):
        out = self.run_sync(head_diff=DIFF.replace("+new", "+newer"))
        self.assertTrue(out.endswith("standing=no:diff-changed-after-approval"))

    def test_non_merge_commit_after_approval_fails(self):
        after = [{"sha": H2, "parents": [{"sha": H1}]}]
        self.assertTrue(self.run_sync(after=after).endswith("standing=no:non-sync-commit-after-approval"))
        # a merge of another branch that is not on main is not a sync either
        after = [{"sha": OWN1, "parents": [{"sha": MAIN1}, {"sha": MAIN2}]}, {"sha": H2, "parents": [{"sha": H1}, {"sha": OWN1}]}]
        self.assertTrue(self.run_sync(after=after).endswith("standing=no:non-sync-commit-after-approval"))

    def test_binary_change_in_the_sync_fails(self):
        binary = "diff --git a/i.png b/i.png\nindex 1..2 100644\nBinary files a/i.png and b/i.png differ\n"
        self.assertTrue(self.run_sync(head_diff=binary.replace("1..2", "1..3"), base_diff=binary)
                        .endswith("standing=no:diff-changed-after-approval"))
        self.assertTrue(self.run_sync(head_diff=binary, base_diff=binary).endswith("synced-after-approval"))

    def test_high_risk_fails(self):
        out = self.run_sync(labels=("risky",))
        self.assertTrue(out.endswith("standing=no:risk-high-after-approval"))

    def test_api_error_fails_closed(self):
        out = self.run_sync(compare_error=W.subprocess.CalledProcessError(1, "gh"))
        self.assertTrue(out.endswith("standing=no:sync-check-unreadable"))
        paged = {"status": "ahead", "total_commits": 300, "commits": [{"sha": H2, "parents": []}]}
        self.assertTrue(self.run_sync(compare_error=paged).endswith("standing=no:sync-check-unreadable"))

    def test_approved_head_not_in_branch_fails(self):
        out = self.run_sync(compare_error={"status": "diverged", "total_commits": 0, "commits": []})
        self.assertTrue(out.endswith("standing=no:approved-head-not-in-branch"))


class ConfigTests(Base):
    def test_load_config_kept_lines(self):
        self.assertEqual(self.cfg["deploy_rules"]["acme/web"], {"type": "workflow", "name": "deploy", "branch": "main"})
        self.assertEqual(self.cfg["deploy_rules"]["acme/app"], {"type": "branch", "name": "prod"})
        self.assertEqual(self.cfg["deploy_rules"]["acme/lib"], {"type": "release-tag"})
        self.assertEqual(len(self.cfg["deploy_rules"]), 3)
        self.assertEqual(
            self.cfg["dagster"],
            {"url": "https://example.invalid/graphql", "env_file": str(self.tmp / ".env"), "token_var": "DAGSTER_TOKEN"},
        )

    def test_backticked_values_are_unwrapped(self):
        self.cfg_path.write_text(CFG_MD.format(tmp=self.tmp).replace("  - acme/app: branch prod", "  - `acme/app`: `branch prod`"))
        self.assertEqual(W.load_config(self.cfg_path)["deploy_rules"]["acme/app"], {"type": "branch", "name": "prod"})

    def test_angle_bracketed_dagster_fields_are_unwrapped(self):
        text = CFG_MD.format(tmp=self.tmp).replace(
            f"Dagster: https://example.invalid/graphql, env file {self.tmp}/.env, token var DAGSTER_TOKEN",
            f"Dagster: <https://example.invalid/graphql>, env file <{self.tmp}/.env>, token var <DAGSTER_TOKEN>",
        )
        self.cfg_path.write_text(text)
        self.assertEqual(W.load_config(self.cfg_path)["dagster"]["token_var"], "DAGSTER_TOKEN")

    def test_template_placeholder_in_dagster_names_the_line(self):
        text = CFG_MD.format(tmp=self.tmp).replace(
            f"Dagster: https://example.invalid/graphql, env file {self.tmp}/.env, token var DAGSTER_TOKEN",
            "Dagster: <https://<org>.dagster.cloud/<deployment>/graphql>, env file <~/path/to/.env>, token var <DAGSTER_CLOUD_API_TOKEN>",
        )
        self.cfg_path.write_text(text)
        with self.assertRaisesRegex(W.WaitError, "`Dagster` line .* template placeholder"):
            W.load_config(self.cfg_path)
        rc, out, err, _ = self.run_with({}, "dagster", "run", "r1")
        self.assertEqual(rc, 2)
        self.assertIn("`Dagster` line", err)

    def test_shipped_template_watches_block_parses(self):
        template = BIN.parent / "config" / "watch.example.md"
        lines = [l for l in template.read_text().splitlines() if not l.startswith("- Dagster:")]
        self.cfg_path.write_text("\n".join(lines))
        self.assertIsNone(W.load_config(self.cfg_path)["dagster"])

    def test_missing_config_file_exits_2(self):
        rc, out, err, _ = self.run_with({}, "pr", "acme/app", "1")
        self.assertEqual(rc, 0)  # pr mode never reads the config
        self.cfg_path.unlink()
        rc, out, err, _ = self.run_with({}, "deploy", "acme/app", "s1")
        self.assertEqual(rc, 2)
        self.assertIn("cannot read config", err)

    def test_parse_duration(self):
        self.assertEqual(W.parse_duration("5m"), timedelta(minutes=5))
        self.assertEqual(W.parse_duration("2h"), timedelta(hours=2))
        self.assertEqual(W.parse_duration("30s"), timedelta(seconds=30))
        self.assertEqual(W.parse_duration("1d"), timedelta(days=1))
        with self.assertRaises(W.WaitError):
            W.parse_duration("soon")

    def test_parse_deploy_rule_grammar(self):
        self.assertEqual(W.parse_deploy_rule("release-tag"), {"type": "release-tag"})
        self.assertEqual(W.parse_deploy_rule("branch prod"), {"type": "branch", "name": "prod"})
        with self.assertRaises(W.WaitError):
            W.parse_deploy_rule("tag v1")


class RollupTests(unittest.TestCase):
    def test_rollup_state_cases(self):
        ok = {"status": "COMPLETED", "conclusion": "SUCCESS"}
        self.assertEqual(W.rollup_state([ok], "BLOCKED"), "green")
        self.assertEqual(W.rollup_state([ok, {"status": "COMPLETED", "conclusion": "FAILURE"}], "BLOCKED"), "failed")
        self.assertEqual(W.rollup_state([{"status": "COMPLETED", "conclusion": "CANCELLED"}], "BLOCKED"), "failed")
        self.assertEqual(W.rollup_state([{"status": "IN_PROGRESS", "conclusion": None}], "BLOCKED"), "pending")
        self.assertEqual(W.rollup_state([{"state": "ERROR"}], "UNSTABLE"), "failed")
        self.assertEqual(W.rollup_state([ok, {"state": "PENDING"}], "BLOCKED"), "pending")
        self.assertEqual(W.rollup_state([{"state": "SUCCESS"}], "BLOCKED"), "green")
        self.assertEqual((W.rollup_state([], "CLEAN"), W.rollup_state([], "BLOCKED")), ("green", "pending"))


class PrTests(Base):
    def pr(self, v, *extra, checks=None):
        table = {"pr view": v}
        if checks is not None:
            table["pr checks"] = checks
        rc, out, err, calls = self.run_with(table, "pr", "acme/app", "7", *extra)
        self.assertEqual(rc, 0, err)
        return out

    def test_ready_approved_clean(self):
        self.assertEqual(self.pr(view()), f"READY 7 {H1} approved")

    def test_ready_no_review_required_when_decision_empty(self):
        for empty in ("", None):
            self.assertEqual(self.pr(view(reviewDecision=empty)), f"READY 7 {H1} no-review-required")

    def test_ready_unstable_lists_failed_optional_checks(self):
        v = view(mergeStateStatus="UNSTABLE", statusCheckRollup=[OK, BAD])
        checks = [{"name": "build", "bucket": "pass"}]
        self.assertEqual(self.pr(v, checks=checks), f"READY 7 {H1} approved optional-failed=lint")
        # no required checks at all: gh exits non-zero, GitHub still allows the merge
        none = subprocess.CalledProcessError(1, ["gh"], stderr="no required checks reported on the 'x' branch")
        self.assertEqual(self.pr(v, checks=none), f"READY 7 {H1} approved optional-failed=lint")

    def test_ready_does_not_append_empty_optional_list(self):
        self.assertEqual(self.pr(view(mergeStateStatus="UNSTABLE")), f"READY 7 {H1} approved")

    def test_pending_checks_block_ready(self):
        for ms in ("UNSTABLE", "CLEAN", "HAS_HOOKS"):
            self.now, self.sleeps = 0.0, []
            v = view(mergeStateStatus=ms, statusCheckRollup=[OK, PENDING])
            self.assertEqual(self.pr(v, "--max", "10m"), "TIMEOUT pr acme/app#7")

    def test_optional_failure_with_other_checks_pending_keeps_waiting(self):
        v = view(mergeStateStatus="UNSTABLE", statusCheckRollup=[BAD, PENDING])
        checks = [{"name": "build", "bucket": "pass"}]
        self.assertEqual(self.pr(v, "--max", "10m", checks=checks), "TIMEOUT pr acme/app#7")

    def test_has_hooks_is_ready(self):
        self.assertEqual(self.pr(view(mergeStateStatus="HAS_HOOKS")), f"READY 7 {H1} approved")

    def test_optional_failure_while_blocked_does_not_fail_the_wait(self):
        v = view(mergeStateStatus="BLOCKED", reviewDecision="REVIEW_REQUIRED", statusCheckRollup=[OK, BAD])
        checks = [{"name": "build", "bucket": "pass"}]
        self.assertEqual(self.pr(v, "--max", "10m", checks=checks), "TIMEOUT pr acme/app#7")

    def test_conflict_behind_and_draft(self):
        self.assertEqual(self.pr(view(mergeStateStatus="DIRTY")), "CONFLICT 7")
        self.assertEqual(self.pr(view(mergeStateStatus="BEHIND")), "BEHIND 7")
        self.assertEqual(self.pr(view(mergeStateStatus="DRAFT"), "--max", "10m"), "TIMEOUT pr acme/app#7")

    def test_required_check_commands(self):
        v = view(mergeStateStatus="BLOCKED", statusCheckRollup=[BAD])
        rc, out, err, calls = self.run_with({"pr view": v, "pr checks": [{"name": "lint", "bucket": "fail"}]}, "pr", "acme/app", "7")
        self.assertEqual(out, "FAILED 7 lint")
        self.assertEqual(calls[1], ["gh", "pr", "checks", "7", "--repo", "acme/app", "--required", "--json", "name,bucket"])

    def test_failed_names_the_checks_and_cancelled_counts(self):
        v = view(mergeStateStatus="BLOCKED", statusCheckRollup=[OK, BAD, {"conclusion": "CANCELLED", "status": "COMPLETED", "name": "e2e"}])
        checks = [{"name": "build", "bucket": "pass"}, {"name": "lint", "bucket": "fail"}, {"name": "e2e", "bucket": "cancel"}]
        self.assertEqual(self.pr(v, checks=checks), "FAILED 7 lint,e2e")

    def test_failed_status_context_uses_context_name(self):
        v = view(mergeStateStatus="BLOCKED", statusCheckRollup=[{"state": "FAILURE", "context": "ci/legacy"}])
        self.assertEqual(self.pr(v, checks=[{"name": "ci/legacy", "bucket": "fail"}]), "FAILED 7 ci/legacy")

    def test_merged_and_closed(self):
        self.assertEqual(self.pr(view(state="MERGED", mergeCommit={"oid": "m9"})), "MERGED 7 m9")
        self.assertEqual(self.pr(view(state="CLOSED")), "CLOSED 7")

    def test_changes_requested(self):
        self.assertEqual(self.pr(view(reviewDecision="CHANGES_REQUESTED", mergeStateStatus="BLOCKED")), "CHANGES_REQUESTED 7")

    def test_head_moved_only_with_sha(self):
        self.assertEqual(self.pr(view(headRefOid=H2), "--sha", H1), f"HEAD_MOVED 7 {H2}")
        self.assertEqual(self.pr(view(headRefOid=H2)), f"READY 7 {H2} approved")
        self.assertEqual(self.pr(view(), "--sha", H1), f"READY 7 {H1} approved")

    def test_terminal_states_win_over_head_moved(self):
        self.assertEqual(self.pr(view(state="MERGED", headRefOid=H2, mergeCommit={"oid": "m9"}), "--sha", H1), "MERGED 7 m9")

    def test_keeps_waiting_then_times_out(self):
        for v in (view(statusCheckRollup=[OK, PENDING], mergeStateStatus="BLOCKED"),
                  view(statusCheckRollup=[], mergeStateStatus="UNKNOWN", reviewDecision=""),
                  view(reviewDecision="REVIEW_REQUIRED", mergeStateStatus="BLOCKED"),
                  view(mergeStateStatus="BLOCKED")):
            self.now, self.sleeps = 0.0, []
            self.assertEqual(self.pr(v, "--max", "20m"), "TIMEOUT pr acme/app#7")
            self.assertEqual(self.sleeps, [300.0] * 4)

    def test_merged_without_merge_commit_keeps_waiting(self):
        self.assertEqual(self.pr(view(state="MERGED"), "--max", "10m"), "TIMEOUT pr acme/app#7")

    def test_event_after_a_few_polls(self):
        views = iter([view(mergeStateStatus="BLOCKED", statusCheckRollup=[PENDING]), view(mergeStateStatus="BLOCKED", statusCheckRollup=[PENDING]), view()])
        with mock.patch.object(W, "run_cmd", side_effect=lambda a: json.dumps(next(views))):
            rc, out, _ = self.main("pr", "acme/app", "7")
        self.assertEqual((rc, out), (0, f"READY 7 {H1} approved"))
        self.assertEqual(self.sleeps, [300.0, 300.0])

    def test_gh_args(self):
        rc, out, err, calls = self.run_with({"pr view": view()}, "pr", "acme/app", "7")
        self.assertEqual(calls[0][:6], ["gh", "pr", "view", "7", "--repo", "acme/app"])
        self.assertIn("--json", calls[0])

    def test_every_override(self):
        self.run_with({"pr view": view(mergeStateStatus="BLOCKED")}, "pr", "acme/app", "7", "--every", "10s", "--max", "30s")
        self.assertEqual(self.sleeps, [10.0] * 3)

    def test_default_max_is_three_days(self):
        self.run_with({"pr view": view(mergeStateStatus="BLOCKED")}, "pr", "acme/app", "7", "--every", "1d")
        self.assertEqual(self.sleeps, [86400.0] * 3)


class ErrorTests(Base):
    def test_transient_errors_retry_then_succeed(self):
        seq = iter([subprocess.CalledProcessError(1, ["gh"], stderr="boom"), subprocess.CalledProcessError(1, ["gh"], stderr="boom"), json.dumps(view())])

        def run(args):
            out = next(seq)
            if isinstance(out, Exception):
                raise out
            return out

        with mock.patch.object(W, "run_cmd", side_effect=run):
            rc, out, _ = self.main("pr", "acme/app", "7")
        self.assertEqual((rc, out), (0, f"READY 7 {H1} approved"))

    def test_three_errors_in_a_row_exit_error_with_first_line(self):
        err = subprocess.CalledProcessError(1, ["gh"], stderr="HTTP 502: bad gateway\nsecond line")
        rc, out, _, _ = self.run_with({"pr view": err}, "pr", "acme/app", "7")
        self.assertEqual((rc, out), (0, "ERROR HTTP 502: bad gateway"))
        self.assertEqual(len(self.sleeps), 2)

    def test_error_streak_resets_after_a_good_poll(self):
        bad = subprocess.CalledProcessError(1, ["gh"], stderr="x")
        pending = json.dumps(view(mergeStateStatus="BLOCKED"))
        seq = iter([bad, bad, pending, bad, bad, json.dumps(view())])

        def run(args):
            out = next(seq)
            if isinstance(out, Exception):
                raise out
            return out

        with mock.patch.object(W, "run_cmd", side_effect=run):
            rc, out, _ = self.main("pr", "acme/app", "7")
        self.assertEqual(out, f"READY 7 {H1} approved")

    def test_bad_json_counts_as_an_error(self):
        rc, out, _, _ = self.run_with({"pr view": "not json"}, "pr", "acme/app", "7")
        self.assertTrue(out.startswith("ERROR "))


class UsageTests(Base):
    def test_usage_errors_exit_2(self):
        for argv in (["pr", "acme/app"], ["pr", "acme/app", "x"], ["nope"], [], ["dagster", "job", "1"]):
            with self.subTest(argv=argv):
                rc, out, err = self.main(*argv)
                self.assertEqual(rc, 2)
                self.assertEqual(out, "")

    def test_bad_duration_exits_2(self):
        rc, out, err = self.main("pr", "acme/app", "7", "--every", "soon")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("bad duration", err)

    def test_every_under_ten_seconds_exits_2(self):
        rc, out, err = self.main("pr", "acme/app", "7", "--every", "5s")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("10s", err)

    def test_sha_must_be_forty_hex_chars(self):
        for bad in ("abc123", "g" * 40, "a" * 39):
            rc, out, err = self.main("pr", "acme/app", "7", "--sha", bad)
            self.assertEqual((rc, out), (2, ""))
            self.assertIn("40", err)

    def test_help_runs(self):
        r = subprocess.run([sys.executable, str(BIN / "wait-for"), "--help"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("wait-for", r.stdout)

    def test_file_is_executable(self):
        self.assertTrue(os.access(BIN / "wait-for", os.X_OK))


class DeployTests(Base):
    def deploy(self, table, repo, *extra):
        rc, out, err, calls = self.run_with(table, "deploy", repo, "s1", *extra)
        self.assertEqual(rc, 0, err)
        return out, calls

    def test_branch_rule(self):
        out, calls = self.deploy({"branches/prod": "h9\n", "compare": "ahead\n"}, "acme/app")
        self.assertEqual(out, "DEPLOYED s1 h9")
        self.assertEqual(calls[0], ["gh", "api", "repos/acme/app/branches/prod", "--jq", ".commit.sha"])
        self.assertEqual(calls[1], ["gh", "api", "repos/acme/app/compare/s1...h9", "--jq", ".status"])

    def test_branch_not_yet_times_out(self):
        out, _ = self.deploy({"branches/prod": "h9\n", "compare": "diverged\n"}, "acme/app", "--max", "10m")
        self.assertEqual(out, "TIMEOUT deploy acme/app s1")

    def test_workflow_failure_exits_deploy_failed(self):
        runs = [
            {"databaseId": 80, "headSha": "n1", "status": "in_progress", "conclusion": ""},
            {"databaseId": 79, "headSha": "old", "status": "completed", "conclusion": "success"},
            {"databaseId": 77, "headSha": "s1", "status": "completed", "conclusion": "failure"},
        ]
        out, calls = self.deploy({"run list": runs, "compare/s1...old": "behind", "compare/s1...s1": "identical"}, "acme/web")
        self.assertEqual(out, "DEPLOY_FAILED s1 77")
        self.assertEqual(calls[0], ["gh", "run", "list", "--repo", "acme/web", "--workflow", "deploy", "--branch", "main",
                                    "--json", "databaseId,headSha,status,conclusion", "--limit", "20"])
        self.assertEqual(len(calls), 3)

    def test_workflow_passes_over_cancelled_and_skipped_runs(self):
        runs = [
            {"databaseId": 83, "headSha": "s1", "status": "completed", "conclusion": "cancelled"},
            {"databaseId": 82, "headSha": "s1", "status": "completed", "conclusion": "skipped"},
            {"databaseId": 81, "headSha": "s1", "status": "completed", "conclusion": "success"},
        ]
        out, calls = self.deploy({"run list": runs, "compare": "identical"}, "acme/web")
        self.assertEqual(out, "DEPLOYED s1 81")
        self.assertEqual(len(calls), 2)  # passed-over runs cost no compare call
        timed_out = [dict(runs[0], conclusion="timed_out")]
        out, _ = self.deploy({"run list": timed_out, "compare": "identical"}, "acme/web")
        self.assertEqual(out, "DEPLOY_FAILED s1 83")
        out, _ = self.deploy({"run list": runs[:2]}, "acme/web", "--max", "10m")
        self.assertEqual(out, "TIMEOUT deploy acme/web s1")

    def test_workflow_newest_five_cap(self):
        old = [{"databaseId": i, "headSha": f"o{i}", "status": "completed", "conclusion": "success"} for i in range(10, 0, -1)]
        out, calls = self.deploy({"run list": old, "compare": "behind"}, "acme/web", "--max", "10m")
        self.assertEqual(out, "TIMEOUT deploy acme/web s1")
        self.assertEqual(len(calls), 3 * (1 + 5))  # three polls

    RELEASE = {"tag": "v1.3", "at": "2026-11-02T18:00:00Z"}

    def release_runs(self, *states):
        return [{"id": i, "name": name, "status": status, "conclusion": conclusion, "created_at": "2026-11-02T18:00:20Z"}
                for i, (name, status, conclusion) in enumerate(states, 1)]

    def release(self, runs, *extra, now="2026-11-02T18:02:00+00:00"):
        table = {"releases/latest": self.RELEASE, "compare": "ahead\n", "commits/v1.3": "t9\n", "actions/runs": runs}
        with mock.patch.object(W, "NOW", lambda: W.datetime.fromisoformat(now)):
            return self.deploy(table, "acme/lib", *extra)

    def test_release_tag_not_contained_keeps_waiting(self):
        table = {"releases/latest": dict(self.RELEASE, tag="v1.2"), "compare": "behind\n"}
        out, calls = self.deploy(table, "acme/lib", "--max", "10m")
        self.assertEqual(out, "TIMEOUT deploy acme/lib s1")
        self.assertEqual(calls[0][:3], ["gh", "api", "repos/acme/lib/releases/latest"])
        self.assertEqual(calls[1], ["gh", "api", "repos/acme/lib/compare/s1...v1.2", "--jq", ".status"])
        self.assertEqual(len(calls), 3 * 2)  # no run lookups until the release has the sha

    def test_release_runs_in_progress_keep_polling(self):
        runs = self.release_runs(("Deploy us", "in_progress", None), ("Deploy eu", "completed", "success"))
        out, calls = self.release(runs, "--max", "10m")
        self.assertEqual(out, "TIMEOUT deploy acme/lib s1")
        self.assertIn("repos/acme/lib/actions/runs?event=release&head_sha=t9&per_page=100", calls[3][2])

    def test_release_runs_all_success_deployed(self):
        runs = self.release_runs(("Deploy us", "completed", "success"), ("Deploy eu", "completed", "success"))
        out, _ = self.release(runs)
        self.assertEqual(out, "DEPLOYED s1 v1.3")

    def test_release_run_failure_deploy_failed(self):
        runs = self.release_runs(("Deploy us", "completed", "success"), ("Deploy eu", "completed", "failure"),
                                 ("Notify", "completed", "cancelled"))
        out, _ = self.release(runs)
        self.assertEqual(out, "DEPLOY_FAILED s1 v1.3 Deploy eu,Notify")

    def test_release_waits_for_every_run_before_failing(self):
        runs = self.release_runs(("Deploy us", "in_progress", None), ("Deploy eu", "completed", "failure"))
        out, _ = self.release(runs, "--max", "10m")
        self.assertEqual(out, "TIMEOUT deploy acme/lib s1")

    def test_release_rerun_replaces_failed_run(self):
        runs = self.release_runs(("Deploy eu", "completed", "failure"), ("Deploy eu", "completed", "success"))
        out, _ = self.release(runs)
        self.assertEqual(out, "DEPLOYED s1 v1.3")

    def test_release_no_runs_waits_out_the_grace_period(self):
        out, _ = self.release([], "--max", "10m", now="2026-11-02T18:01:00+00:00")
        self.assertEqual(out, "TIMEOUT deploy acme/lib s1")
        out, _ = self.release([], now="2026-11-02T18:06:00+00:00")
        self.assertEqual(out, "DEPLOYED s1 v1.3 no-release-runs")

    def test_release_ignores_runs_from_an_earlier_release(self):
        old = [dict(r, created_at="2026-10-01T00:00:00Z") for r in self.release_runs(("Deploy us", "completed", "success"))]
        out, _ = self.release(old, "--max", "10m", now="2026-11-02T18:01:00+00:00")
        self.assertEqual(out, "TIMEOUT deploy acme/lib s1")

    def test_repo_without_rule_exits_2(self):
        rc, out, err, calls = self.run_with({}, "deploy", "acme/other", "s1")
        self.assertEqual((rc, out, calls), (2, "", []))
        self.assertIn("acme/other", err)

    def test_default_max_is_four_hours(self):
        self.deploy({"branches/prod": "h9\n", "compare": "diverged\n"}, "acme/app", "--every", "1h")
        self.assertEqual(self.sleeps, [3600.0] * 4)


class DagsterTests(Base):
    def setUp(self):
        super().setUp()
        os.environ["DAGSTER_TOKEN"] = "t1"

    def run_gql(self, replies, *argv):
        seq = iter(replies)
        with mock.patch.object(W, "gql", side_effect=lambda *a: next(seq)) as g:
            result = self.main(*argv)
        return result + (g,)

    def test_backfill_state_terminal_rule(self):
        mk = lambda st, n, runs: {"__typename": "PartitionBackfill", "status": st, "numPartitions": n,
                                  "partitionStatuses": {"results": [{"partitionName": str(i), "runId": None, "runStatus": s} for i, s in enumerate(runs)]}}
        self.assertEqual(W.backfill_state(mk("REQUESTED", 3, ["SUCCESS", "SUCCESS"])), "RUNNING")
        self.assertEqual(W.backfill_state(mk("COMPLETED", 2, ["SUCCESS", "STARTED"])), "RUNNING")
        self.assertEqual(W.backfill_state(mk("COMPLETED", 2, ["SUCCESS", "SUCCESS"])), "SUCCESS")
        self.assertEqual(W.backfill_state(mk("COMPLETED", 2, ["SUCCESS", "FAILURE"])), "FAILURE")
        self.assertEqual(W.backfill_state(mk("CANCELED", 2, ["SUCCESS", None])), "FAILURE")
        self.assertEqual(W.backfill_state({"__typename": "PythonError", "message": "x"}), "UNKNOWN")

    def test_backfill_terminal_status_without_partition_results(self):
        mk = lambda st: {"__typename": "PartitionBackfill", "status": st, "numPartitions": 0, "partitionStatuses": {"results": []}}
        for st in ("COMPLETED", "COMPLETED_SUCCESS"):
            self.assertEqual(W.backfill_state(mk(st)), "SUCCESS")
        for st in ("COMPLETED_FAILED", "FAILED", "CANCELED", "CANCELLED"):
            self.assertEqual(W.backfill_state(mk(st)), "FAILURE")
        self.assertEqual(W.backfill_state(mk("REQUESTED")), "RUNNING")

    def test_backfill_failed_status_beats_successful_partitions(self):
        part = lambda s: {"partitionName": "p", "runId": "r", "runStatus": s}
        b = {"__typename": "PartitionBackfill", "status": "COMPLETED_FAILED", "numPartitions": 1, "partitionStatuses": {"results": [part("SUCCESS")]}}
        self.assertEqual(W.backfill_state(b), "FAILURE")
        b["status"] = "COMPLETED_SUCCESS"
        self.assertEqual(W.backfill_state(b), "SUCCESS")

    def test_run_running_then_success(self):
        run = lambda s: {"runOrError": {"__typename": "Run", "runId": "r1", "status": s}}
        rc, out, err, g = self.run_gql([run("STARTED"), run("SUCCESS")], "dagster", "run", "r1")
        self.assertEqual((rc, out), (0, "SUCCEEDED"))
        self.assertEqual(g.call_args.args, ("https://example.invalid/graphql", "t1", W.RUN_QUERY, {"id": "r1"}))
        self.assertEqual(self.sleeps, [300.0])

    def test_run_failure_and_canceled(self):
        for status in ("FAILURE", "CANCELED"):
            rc, out, err, g = self.run_gql([{"runOrError": {"__typename": "Run", "runId": "r1", "status": status}}], "dagster", "run", "r1")
            self.assertEqual(out, f"FAILED {status}")

    def test_run_not_found_ends_as_error(self):
        rc, out, err, g = self.run_gql([{"runOrError": {"__typename": "RunNotFoundError"}}] * 3, "dagster", "run", "r1")
        self.assertEqual(out, "ERROR run r1: RunNotFoundError")

    def test_backfill(self):
        payload = {"__typename": "PartitionBackfill", "id": "b1", "status": "COMPLETED", "numPartitions": 1,
                   "partitionStatuses": {"results": [{"partitionName": "p", "runId": "r", "runStatus": "SUCCESS"}]}}
        rc, out, err, g = self.run_gql([{"partitionBackfillOrError": payload}], "dagster", "backfill", "b1")
        self.assertEqual(out, "SUCCEEDED")
        self.assertEqual(g.call_args.args[2:], (W.BACKFILL_QUERY, {"id": "b1"}))

    def test_backfill_not_terminal_times_out(self):
        payload = {"__typename": "PartitionBackfill", "id": "b1", "status": "REQUESTED", "numPartitions": 2,
                   "partitionStatuses": {"results": [{"partitionName": "p", "runId": "r", "runStatus": "SUCCESS"}]}}
        rc, out, err, g = self.run_gql([{"partitionBackfillOrError": payload}] * 5, "dagster", "backfill", "b1", "--max", "10m")
        self.assertEqual(out, "TIMEOUT dagster backfill b1")

    def test_default_max_is_twelve_hours(self):
        reply = {"runOrError": {"__typename": "Run", "runId": "r1", "status": "STARTED"}}
        self.run_gql([reply] * 20, "dagster", "run", "r1", "--every", "6h")
        self.assertEqual(self.sleeps, [21600.0] * 2)

    def test_load_env_file_sets_missing_vars_only(self):
        env = self.tmp / ".env"
        env.write_text('# comment\nexport DAGSTER_TOKEN="t1"\nOTHER_X=\'q v\'\nPRESET_X=new\nnot a line\n')
        os.environ["PRESET_X"] = "old"
        os.environ.pop("OTHER_X", None)
        W.load_env_file(env)
        self.assertEqual((os.environ["DAGSTER_TOKEN"], os.environ["OTHER_X"], os.environ["PRESET_X"]), ("t1", "q v", "old"))
        W.load_env_file(self.tmp / "missing.env")  # a missing file is not an error here

    def test_token_read_from_env_file(self):
        os.environ.pop("DAGSTER_TOKEN")
        (self.tmp / ".env").write_text("DAGSTER_TOKEN=t7\n")
        reply = {"runOrError": {"__typename": "Run", "runId": "r1", "status": "SUCCESS"}}
        rc, out, err, g = self.run_gql([reply], "dagster", "run", "r1")
        self.assertEqual(out, "SUCCEEDED")
        self.assertEqual(g.call_args.args[1], "t7")

    def test_missing_token_exits_2_without_polling(self):
        os.environ.pop("DAGSTER_TOKEN")
        rc, out, err, g = self.run_gql([], "dagster", "run", "r1")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("DAGSTER_TOKEN", err)
        self.assertEqual(g.call_count, 0)

    def test_no_dagster_line_exits_2(self):
        self.cfg_path.write_text("\n".join(l for l in CFG_MD.format(tmp=self.tmp).splitlines() if "Dagster" not in l))
        rc, out, err, g = self.run_gql([], "dagster", "run", "r1")
        self.assertEqual(rc, 2)

    def test_gql_posts_with_token_header_and_raises_on_errors(self):
        class Resp:
            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps(self.body).encode()

        with mock.patch.object(W.urllib.request, "urlopen", return_value=Resp({"data": {"x": 1}})) as uo:
            self.assertEqual(W.gql("https://example.invalid/graphql", "t1", "query{x}", {"a": 1}), {"x": 1})
        req = uo.call_args.args[0]
        self.assertEqual((req.get_method(), req.get_header("Dagster-cloud-api-token"), req.get_header("Content-type")),
                         ("POST", "t1", "application/json"))
        self.assertEqual(json.loads(req.data), {"query": "query{x}", "variables": {"a": 1}})
        self.assertEqual(uo.call_args.kwargs["timeout"], 60)
        with mock.patch.object(W.urllib.request, "urlopen", return_value=Resp({"errors": [{"message": "nope"}]})):
            with self.assertRaisesRegex(RuntimeError, "nope"):
                W.gql("https://example.invalid/graphql", "t1", "query{x}", {})

    def test_token_never_printed(self):
        os.environ["DAGSTER_TOKEN"] = "sekret-123"
        with mock.patch.object(W, "gql", side_effect=RuntimeError("401 for token sekret-123")):
            rc, out, err = self.main("dagster", "run", "r1")
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith("ERROR "))
        self.assertNotIn("sekret-123", out + err)


SLACK_MD = """### Work board (`board` skill)
- Slack user id: U0SELF

### Watches (`watch` skill)
- Connectors: slack mcp__plugin_slack_slack__
- Slack poll: on
- Slack poll triggers: mentions, dms
- Slack poll user groups: @team-a
- Slack poll ignore: C0NOISE
- Slack poll state file: {tmp}/state/slack-poll.json
"""


def claude_out(events, cost=0.004, wrap="Here you go: {}"):
    answer = wrap.format(json.dumps({"events": events}))
    return json.dumps([{"type": "system", "subtype": "init"},
                       {"type": "result", "is_error": False, "result": answer, "total_cost_usd": cost}])


def ev(ts, **kw):
    base = {"channel_id": "D0DM", "channel_name": "DM with A", "ts": ts, "thread_ts": None, "author": "A",
            "author_id": "U0OTHER", "kind": "dm", "text": "hi", "permalink": "https://example.invalid/p"}
    base.update(kw)
    return base


class SlackTests(Base):
    def setUp(self):
        super().setUp()
        self.cfg_path.write_text(SLACK_MD.format(tmp=self.tmp))
        self.state = self.tmp / "state" / "slack-poll.json"
        for target, repl in (("NOW", lambda: W.datetime(2026, 1, 5, 12, 0, tzinfo=W.timezone.utc)),
                             ("PLUGIN_CACHE", str(self.tmp / "no-cache")),
                             ("PLUGIN_SYNCED", str(self.tmp / "no-synced")), ("USER_SETTINGS", ())):
            p = mock.patch.object(W, target, repl)
            p.start()
            self.addCleanup(p.stop)
        self.plugin = self.tmp / "no-cache" / "market" / "slack" / "1.0.0"
        self.plugin.mkdir(parents=True)
        (self.plugin / ".mcp.json").write_text(json.dumps({"mcpServers": {"slack": {"type": "http", "url": "https://example.invalid"}}}))

    def slack(self, outputs, *argv):
        seq = iter(outputs)
        calls = []

        def run(args, cwd):
            calls.append((list(args), cwd))
            out = next(seq)
            if isinstance(out, Exception):
                raise out
            return out

        with mock.patch.object(W, "run_claude", side_effect=run):
            rc, out, err = self.main("slack", *argv)
        return rc, out, err, calls

    def test_once_no_events_prints_nothing_and_saves_cursor(self):
        rc, out, err, calls = self.slack([claude_out([])], "--once")
        self.assertEqual((rc, out), (0, "NOTHING"), err)
        state = json.loads(self.state.read_text())
        self.assertEqual(state["cursor"], int(W.NOW().timestamp()))
        self.assertEqual(state["seen"], [])
        prompt = calls[0][0][2]
        self.assertIn("U0SELF", prompt)
        self.assertIn(str(int(W.NOW().timestamp()) - 15 * 60), prompt)  # first run looks back 15 minutes
        self.assertIn("mentions, dms", prompt)
        self.assertNotIn("{{", prompt)

    def test_new_events_write_file_and_print_one_line(self):
        rc, out, err, calls = self.slack([claude_out([ev("1.1"), ev("1.2", text="x" * 900)])], "--once")
        word, count, path = out.split(" ")
        self.assertEqual((rc, word, count), (0, "SLACK", "2"))
        data = json.loads(Path(path).read_text())
        self.assertEqual([e["ts"] for e in data["events"]], ["1.1", "1.2"])
        self.assertEqual(len(data["events"][1]["text"]), 500)
        self.assertEqual(Path(path).parent, self.tmp / "state" / "slack-poll-events")
        self.assertEqual(calls[0][1], str(self.tmp / "state" / "slack-poll-events"))  # neutral cwd
        self.assertEqual(json.loads(self.state.read_text())["seen"], ["D0DM:1.1", "D0DM:1.2"])

    def test_seen_messages_are_not_reported_again(self):
        self.slack([claude_out([ev("1.1")])], "--once")
        rc, out, _, calls = self.slack([claude_out([ev("1.1"), ev("1.3")])], "--once")
        self.assertEqual(out.split(" ")[1], "1")
        # the second run searches from the saved cursor minus the overlap
        self.assertIn(str(int(W.NOW().timestamp()) - 60), calls[0][0][2])
        rc, out, _, _ = self.slack([claude_out([ev("1.1"), ev("1.3")])], "--once")
        self.assertEqual(out, "NOTHING")

    def test_own_and_ignored_messages_dropped(self):
        events = [ev("1.1", author_id="U0SELF"), ev("1.2", channel_id="C0NOISE"), ev("", channel_id="")]
        rc, out, _, _ = self.slack([claude_out(events)], "--once")
        self.assertEqual(out, "NOTHING")

    def test_parse_failures_count_toward_max_errors(self):
        bad = [json.dumps({"type": "result", "result": "no json here"}),
               json.dumps([{"type": "result", "is_error": True, "subtype": "error_max_budget_usd"}]),
               subprocess.CalledProcessError(1, ["claude"], stderr="not logged in")]
        rc, out, _, calls = self.slack(bad)
        self.assertEqual((rc, out), (0, "ERROR not logged in"))
        self.assertEqual(len(calls), 3)
        self.assertFalse(self.state.exists())

    def test_once_reports_a_parse_failure_as_error(self):
        rc, out, _, _ = self.slack(["not json"], "--once")
        self.assertTrue(out.startswith("ERROR "))

    def test_loop_sleeps_until_an_event(self):
        rc, out, _, calls = self.slack([claude_out([]), claude_out([]), claude_out([ev("2.1")])], "--every", "1m")
        self.assertTrue(out.startswith("SLACK 1 "))
        self.assertEqual(self.sleeps, [60.0, 60.0])

    def test_default_max_is_twelve_hours(self):
        rc, out, _, calls = self.slack([claude_out([])] * 3, "--every", "6h")
        self.assertEqual(out, "TIMEOUT slack")

    def test_command_is_read_only_and_cheap(self):
        _, _, _, calls = self.slack([claude_out([])], "--once")
        args = calls[0][0]
        self.assertEqual(args[:2], ["claude", "-p"])
        for flag, value in (("--model", "haiku"), ("--tools", ""), ("--permission-mode", "dontAsk"),
                            ("--output-format", "json")):
            self.assertEqual(args[args.index(flag) + 1], value)
        allowed = args[args.index("--allowedTools") + 1]
        denied = args[args.index("--disallowedTools") + 1]
        self.assertIn("mcp__plugin_slack_slack__slack_search_public_and_private", allowed)
        self.assertNotIn("send", allowed)
        self.assertIn("mcp__plugin_slack_slack__slack_send_message_draft", denied)

    def test_missing_plugin_stops_once_with_error(self):
        (self.plugin / ".mcp.json").unlink()
        rc, out, _, calls = self.slack([claude_out([])], "--once")
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith("ERROR slack plugin-missing"), out)
        self.assertEqual(calls, [])  # nothing is run without the plugin
        self.assertFalse(self.state.exists())

    def test_missing_plugin_stops_the_loop_at_once(self):
        (self.plugin / ".mcp.json").unlink()
        rc, out, _, calls = self.slack([claude_out([])])
        self.assertEqual(rc, 0)
        self.assertTrue(out.startswith("ERROR slack plugin-missing"), out)
        self.assertEqual(calls, [])

    def test_plugin_mcp_config_is_found(self):
        _, _, _, calls = self.slack([claude_out([])], "--once")
        args = calls[0][0]
        self.assertIn("--strict-mcp-config", args)
        self.assertEqual(json.loads(args[args.index("--mcp-config") + 1]),
                         {"mcpServers": {"plugin:slack:slack": {"type": "http", "url": "https://example.invalid"}}})

    def test_synced_plugin_mcp_config_is_found_by_manifest_name(self):
        # org-synced plugins live under synced/<org ids>/<plugin uuid>/, so the name comes from plugin.json
        (self.plugin / ".mcp.json").unlink()
        synced = self.tmp / "no-synced" / "org_ws" / "afe29730-uuid"
        (synced / ".claude-plugin").mkdir(parents=True)
        (synced / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "slack"}))
        (synced / ".mcp.json").write_text(json.dumps({"slack": {"type": "http", "url": "https://synced.invalid"}}))
        _, _, _, calls = self.slack([claude_out([])], "--once")
        args = calls[0][0]
        self.assertEqual(json.loads(args[args.index("--mcp-config") + 1]),
                         {"mcpServers": {"plugin:slack:slack": {"type": "http", "url": "https://synced.invalid"}}})

    def test_synced_plugin_without_manifest_is_skipped(self):
        (self.plugin / ".mcp.json").unlink()
        synced = self.tmp / "no-synced" / "org_ws" / "slack"
        synced.mkdir(parents=True)
        (synced / ".mcp.json").write_text(json.dumps({"slack": {"type": "http", "url": "https://synced.invalid"}}))
        rc, out, _, calls = self.slack([claude_out([])], "--once")
        self.assertTrue(out.startswith("ERROR slack plugin-missing"), out)
        self.assertEqual(calls, [])

    def test_since_overrides_cursor(self):
        _, _, _, calls = self.slack([claude_out([])], "--once", "--since", "2h")
        self.assertIn(str(int(W.NOW().timestamp()) - 7200), calls[0][0][2])

    def test_poll_off_or_missing_user_exits_2(self):
        self.cfg_path.write_text(SLACK_MD.format(tmp=self.tmp).replace("Slack poll: on", "Slack poll: off"))
        rc, out, err, _ = self.slack([], "--once")
        self.assertEqual((rc, out), (2, ""))
        self.assertIn("Slack poll", err)
        self.cfg_path.write_text(SLACK_MD.format(tmp=self.tmp).replace("U0SELF", "<U0XXXXXXX>"))
        rc, out, err, _ = self.slack([], "--once")
        self.assertEqual(rc, 2)
        self.assertIn("Slack user id", err)

    def test_unknown_trigger_and_empty_keywords_exit_2(self):
        for line, msg in (("mentions, nope", "unknown"), ("mentions, keywords", "keywords")):
            self.cfg_path.write_text(SLACK_MD.format(tmp=self.tmp).replace("mentions, dms", line))
            rc, out, err, _ = self.slack([], "--once")
            self.assertEqual(rc, 2)
            self.assertIn(msg, err)

    def test_shipped_prompt_has_one_text_block(self):
        template = W.slack_prompt_template()
        for name in ("slack_user_id", "after", "triggers", "user_groups", "keywords", "ignore"):
            self.assertIn("{{" + name + "}}", template)

    def test_shipped_template_slack_lines_parse(self):
        template = "\n".join((BIN.parent / "config" / f"{n}.example.md").read_text() for n in ("board", "watch"))
        self.assertIn("- Slack poll:", template)
        self.cfg_path.write_text(template.replace("- Slack poll: <on|off>", "- Slack poll: on").replace("<U0XXXXXXX>", "U0SELF"))
        cfg = W.load_slack_config(self.cfg_path)
        self.assertEqual(cfg["triggers"], list(W.SLACK_DEFAULT_TRIGGERS))
        self.assertEqual(cfg["model"], "haiku")
        self.assertEqual(cfg["quiet"], [])  # the example line is a placeholder: nothing is quiet by default
        self.assertEqual(cfg["channels"], [])  # likewise no watched channels


def claude_answer(obj, cost=0.004):
    return json.dumps([{"type": "result", "is_error": False, "result": json.dumps(obj), "total_cost_usd": cost}])


def gdm(ts, **kw):
    return ev(ts, **{"channel_id": "G0GROUP", "channel_name": "group", "kind": "group-dm", "text": "lunch?", **kw})


class GroupDmTests(SlackTests):
    def setUp(self):
        super().setUp()
        self.md = SLACK_MD.format(tmp=self.tmp).replace("mentions, dms", "mentions, dms, group-dms, thread-replies")
        self.cfg_path.write_text(self.md)
        self.held = self.tmp / "state" / "slack-poll-held.jsonl"
        W._warned.clear()

    def poll(self, events, **extra):
        rc, out, err, calls = self.slack([claude_answer({"events": events, **extra})], "--once")
        self.assertEqual(rc, 0, err)
        return out, calls

    def held_lines(self):
        return [json.loads(l) for l in self.held.read_text().splitlines()] if self.held.exists() else []

    def reported(self, out):
        return [] if out == "NOTHING" else [e["ts"] for e in json.loads(Path(out.split(" ")[2]).read_text())["events"]]

    def test_chatter_is_held_marked_seen_and_wakes_no_one(self):
        out, _ = self.poll([gdm("1.1"), gdm("1.2")], user_first_name="Sam")
        self.assertEqual(out, "NOTHING")
        held = self.held_lines()
        self.assertEqual([h["ts"] for h in held], ["1.1", "1.2"])
        self.assertEqual(held[0]["held_at"], "2026-01-05T12:00:00Z")
        self.assertEqual(held[0]["text"], "lunch?")
        self.assertEqual(json.loads(self.state.read_text())["seen"], ["G0GROUP:1.1", "G0GROUP:1.2"])
        out, _ = self.poll([gdm("1.1")])
        self.assertEqual(out, "NOTHING")
        self.assertEqual(len(self.held_lines()), 2)  # not held twice

    def test_rule1_id_mention_is_reported(self):
        out, _ = self.poll([gdm("1.1", text="can <@U0SELF> look?"), gdm("1.2")])
        self.assertEqual(self.reported(out), ["1.1"])
        self.assertEqual([h["ts"] for h in self.held_lines()], ["1.2"])

    def test_rule1_first_name_whole_word_only(self):
        self.cfg_path.write_text(self.md + "- Slack poll user name: Sam Smith\n")
        events = [gdm("1.1", text="sam, can you check?"), gdm("1.2", text="Samantha said so"),
                  gdm("1.3", text="ask Sam."), gdm("1.4", text="the sample is ready")]
        out, calls = self.poll(events)
        self.assertEqual(self.reported(out), ["1.1", "1.3"])
        self.assertEqual([h["ts"] for h in self.held_lines()], ["1.2", "1.4"])
        self.assertIn("User first name: Sam\n", calls[0][0][2])

    def test_rule2_thread_reply_kind_is_reported(self):
        out, _ = self.poll([gdm("1.1", kind="thread-reply", thread_ts="1.0"), gdm("1.2")])
        self.assertEqual(self.reported(out), ["1.1"])
        prompt = W.slack_prompt_template()
        self.assertIn("thread-reply, keyword, channel, group-dm.", prompt)  # thread replies win over group-dm

    def test_rule3_user_active_group_dm_is_reported(self):
        out, calls = self.poll([gdm("1.1"), gdm("1.2", channel_id="G0OTHER")], user_active_mpims=["G0GROUP"])
        self.assertEqual(self.reported(out), ["1.1"])
        self.assertEqual([h["channel_id"] for h in self.held_lines()], ["G0OTHER"])
        self.assertIn(f"window starts at Unix time: {int(W.NOW().timestamp()) - 15 * 60 - 3600}", calls[0][0][2])

    def test_lookback_is_configurable(self):
        self.cfg_path.write_text(self.md + "- Slack poll group-dms lookback: 2h\n")
        _, calls = self.poll([])
        self.assertIn(f"window starts at Unix time: {int(W.NOW().timestamp()) - 15 * 60 - 7200}", calls[0][0][2])

    def test_other_kinds_are_never_held(self):
        out, _ = self.poll([ev("1.1"), ev("1.2", kind="mention", channel_id="C0X"),
                            ev("1.3", kind="user-group", channel_id="G0GROUP")])
        self.assertEqual(self.reported(out), ["1.1", "1.2", "1.3"])
        self.assertEqual(self.held_lines(), [])

    def test_off_switch_reports_everything(self):
        self.cfg_path.write_text(self.md + "- Slack poll group-dms: all\n")
        out, calls = self.poll([gdm("1.1"), gdm("1.2")])
        self.assertEqual(self.reported(out), ["1.1", "1.2"])
        self.assertFalse(self.held.exists())
        self.assertIn("window starts at Unix time: none", calls[0][0][2])
        self.assertIn("User first name: not needed", calls[0][0][2])

    def test_bad_mode_exits_2(self):
        self.cfg_path.write_text(self.md + "- Slack poll group-dms: some\n")
        rc, out, err, _ = self.slack([], "--once")
        self.assertEqual(rc, 2)
        self.assertIn("group-dms", err)

    def test_old_answer_format_without_extras_still_works(self):
        rc, out, err, _ = self.slack([claude_out([gdm("1.1"), ev("1.2")])], "--once")
        self.assertEqual(self.reported(out), ["1.2"])
        self.assertEqual([h["ts"] for h in self.held_lines()], ["1.1"])
        self.assertEqual(W.parse_extras({"events": []}), (set(), ""))
        self.assertEqual(W.parse_extras({"events": [], "user_active_mpims": "G1", "user_first_name": 3}), (set(), ""))

    def test_name_is_looked_up_once_then_cached(self):
        _, calls = self.poll([gdm("1.1", text="Sam?")], user_first_name="Sam")
        self.assertIn("User first name: look up", calls[0][0][2])
        self.assertEqual(json.loads(self.state.read_text())["user_name"], "Sam")
        out, calls = self.poll([gdm("1.2", text="Sam?")])
        self.assertIn("User first name: Sam\n", calls[0][0][2])
        self.assertEqual(self.reported(out), ["1.2"])

    def test_trigger_off_skips_the_extra_search(self):
        self.cfg_path.write_text(SLACK_MD.format(tmp=self.tmp))
        _, calls = self.poll([])
        self.assertIn("window starts at Unix time: none", calls[0][0][2])

    def test_active_group_dm_search_is_newest_first(self):
        prompt = W.slack_prompt_template()
        line = next(l for l in prompt.splitlines() if l.startswith("- active group DMs:"))
        self.assertIn('sort_dir "desc"', line)

    def test_active_window_covers_the_whole_search_window(self):
        _, _, _, calls = self.slack([claude_answer({"events": []})], "--once", "--since", "3h")
        self.assertIn(f"window starts at Unix time: {int(W.NOW().timestamp()) - 4 * 3600}", calls[0][0][2])

    def test_mentions_recipe_covers_group_dms_and_mention_kind_is_never_held(self):
        line = next(l for l in W.slack_prompt_template().splitlines() if l.startswith("- mentions:"))
        self.assertIn("mpim", line)
        out, _ = self.poll([gdm("1.1", kind="mention", text="@Sam Smith can you look?")])
        self.assertEqual(self.reported(out), ["1.1"])

    def test_only_exact_group_dm_kind_is_held(self):
        out, _ = self.poll([gdm("1.1", kind="thread-reply"), gdm("1.2", kind="Group-DM"), gdm("1.3", kind=None),
                            gdm("1.4")])
        self.assertEqual(self.reported(out), ["1.1", "1.2", "1.3"])
        self.assertEqual([h["ts"] for h in self.held_lines()], ["1.4"])

    def test_thread_replies_run_for_group_dms_even_when_trigger_off(self):
        self.cfg_path.write_text(self.md.replace("group-dms, thread-replies", "group-dms"))
        _, calls = self.poll([])
        self.assertIn("Enabled triggers: mentions, dms, group-dms, thread-replies-mpim\n", calls[0][0][2])
        self.assertIn("- thread-replies-mpim:", W.slack_prompt_template())
        self.cfg_path.write_text(self.md)
        _, calls = self.poll([])
        self.assertNotIn("thread-replies-mpim\n", calls[0][0][2])
        self.cfg_path.write_text(self.md.replace("group-dms, thread-replies", "group-dms") + "- Slack poll group-dms: all\n")
        _, calls = self.poll([])
        self.assertNotIn("thread-replies-mpim\n", calls[0][0][2])

    def test_bad_looked_up_name_is_not_cached_and_warns_once(self):
        for bad in ("", "S", "Sam Smith!", "4ever", "<unknown>"):
            W._warned.clear()
            self.state.unlink(missing_ok=True)
            rc, out, err, calls = self.slack([claude_answer({"events": [gdm("1.1", text=bad or "x")],
                                                             "user_first_name": bad})], "--once")
            name = bad.split()[0] if bad.split() else ""
            if W.valid_name(name):
                continue
            self.assertEqual(out, "NOTHING", bad)
            self.assertEqual(json.loads(self.state.read_text())["user_name"], "", bad)
            self.assertEqual(err.count("WARN slack user-name"), 1, bad)
            self.assertIn("Slack poll user name:", err)
        # once per process: a second bad lookup in the same process says nothing
        rc, out, err, calls = self.slack([claude_answer({"events": [], "user_first_name": ""})], "--once")
        self.assertIn("User first name: look up", calls[0][0][2])
        self.assertNotIn("WARN", err)

    def test_bad_cached_name_is_ignored_and_config_wins(self):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        self.state.write_text(json.dumps({"cursor": None, "seen": [], "user_name": "x"}))
        _, calls = self.poll([])
        self.assertIn("User first name: look up", calls[0][0][2])
        self.state.write_text(json.dumps({"cursor": None, "seen": [], "user_name": "Sam"}))
        self.cfg_path.write_text(self.md + "- Slack poll user name: Alex\n")
        out, calls = self.poll([gdm("1.1", text="Sam?"), gdm("1.2", text="alex?")])
        self.assertIn("User first name: Alex\n", calls[0][0][2])
        self.assertEqual(self.reported(out), ["1.2"])

    def test_state_is_saved_before_held_lines(self):
        with mock.patch.object(W, "append_held", side_effect=OSError("disk full")):
            rc, out, err, _ = self.slack([claude_answer({"events": [gdm("1.1")]})], "--once")
        self.assertTrue(out.startswith("ERROR "), out)
        self.assertEqual(json.loads(self.state.read_text())["seen"], ["G0GROUP:1.1"])

    def test_held_key_already_in_the_file_is_not_added_again(self):
        self.held.parent.mkdir(parents=True, exist_ok=True)
        self.held.write_text(json.dumps({**gdm("1.1"), "held_at": "2026-01-05T11:00:00Z"}) + "\n")
        self.poll([gdm("1.1"), gdm("1.2")])
        self.assertEqual([h["ts"] for h in self.held_lines()], ["1.1", "1.2"])

    def test_held_lines_older_than_14_days_are_dropped(self):
        self.held.parent.mkdir(parents=True, exist_ok=True)
        old = [{**gdm("0.1"), "held_at": "2025-12-21T11:59:59Z"},  # 14 days and 1 second ago
               {**gdm("0.2"), "held_at": "2025-12-23T12:00:00Z"}]
        self.held.write_text("".join(json.dumps(h) + "\n" for h in old) + "not json\n")
        self.poll([gdm("1.1")])
        self.assertEqual([h["ts"] for h in self.held_lines()], ["0.2", "1.1"])
        self.assertFalse(self.held.with_name(self.held.name + ".tmp").exists())


class QuietTests(SlackTests):
    def setUp(self):
        super().setUp()
        self.digest = self.tmp / "state" / "slack-poll-digest.jsonl"
        self.cfg_path.write_text(SLACK_MD.format(tmp=self.tmp) + "- Slack poll quiet: ack, bot, fyi\n")

    def poll(self, events):
        rc, out, err, _ = self.slack([claude_answer({"events": events})], "--once")
        self.assertEqual(rc, 0, err)
        return out

    def digest_lines(self):
        return [json.loads(l) for l in self.digest.read_text().splitlines()] if self.digest.exists() else []

    def test_ack_and_bot_go_to_the_digest_and_wake_no_one(self):
        out = self.poll([ev("1.1", hint="ack", kind="thread-reply"), ev("1.2", hint="bot", kind="user-group")])
        self.assertEqual(out, "NOTHING")
        lines = self.digest_lines()
        self.assertEqual([l["ts"] for l in lines], ["1.1", "1.2"])
        self.assertEqual(lines[0]["quiet_at"], "2026-01-05T12:00:00Z")
        self.assertEqual(json.loads(self.state.read_text())["seen"], ["D0DM:1.1", "D0DM:1.2"])

    def test_mixed_batch_wakes_with_only_the_ask(self):
        out = self.poll([ev("1.1", hint="fyi", kind="user-group"), ev("1.2", hint="ask", kind="user-group"),
                         ev("1.3", hint="ACK", kind="thread-reply")])
        word, count, path = out.split(" ")
        self.assertEqual((word, count), ("SLACK", "1"))
        self.assertEqual([e["ts"] for e in json.loads(Path(path).read_text())["events"]], ["1.2"])
        self.assertEqual([l["ts"] for l in self.digest_lines()], ["1.1", "1.3"])

    def test_missing_or_unknown_hint_wakes(self):
        out = self.poll([ev("1.1"), ev("1.2", hint="maybe")])
        self.assertTrue(out.startswith("SLACK 2 "), out)
        self.assertFalse(self.digest.exists())

    def test_dms_and_mentions_always_wake(self):
        out = self.poll([ev("1.1", hint="fyi"), ev("1.2", hint="ack", kind="mention", channel_id="C0X")])
        self.assertTrue(out.startswith("SLACK 2 "), out)
        self.assertFalse(self.digest.exists())

    def test_no_quiet_line_quiets_nothing(self):
        self.cfg_path.write_text(SLACK_MD.format(tmp=self.tmp))
        out = self.poll([ev("1.1", hint="fyi", kind="user-group"), ev("1.2", hint="bot", kind="thread-reply")])
        self.assertTrue(out.startswith("SLACK 2 "), out)
        self.assertFalse(self.digest.exists())

    def test_quiet_none_wakes_on_everything(self):
        self.cfg_path.write_text(SLACK_MD.format(tmp=self.tmp) + "- Slack poll quiet: none\n")
        out = self.poll([ev("1.1", hint="ack", kind="user-group"), ev("1.2", hint="bot", kind="user-group")])
        self.assertTrue(out.startswith("SLACK 2 "), out)
        self.assertFalse(self.digest.exists())

    def test_bad_quiet_word_exits_2(self):
        self.cfg_path.write_text(SLACK_MD.format(tmp=self.tmp) + "- Slack poll quiet: ack, chatter\n")
        rc, out, err, _ = self.slack([], "--once")
        self.assertEqual(rc, 2)
        self.assertIn("chatter", err)
        self.assertIn("ack, bot, fyi", err)


def chan(ts, **kw):
    return ev(ts, **{"channel_id": "C0WATCH", "channel_name": "watched", "kind": "channel", "text": "status?", **kw})


class ChannelTests(SlackTests):
    def setUp(self):
        super().setUp()
        self.digest = self.tmp / "state" / "slack-poll-digest.jsonl"
        self.md = SLACK_MD.format(tmp=self.tmp) + "- Slack poll channels: C0WATCH, #other-room\n"
        self.cfg_path.write_text(self.md)

    def poll(self, events):
        rc, out, err, calls = self.slack([claude_answer({"events": events})], "--once")
        self.assertEqual(rc, 0, err)
        return out, calls[0][0][2]

    def reported(self, out):
        word, _, path = out.split(" ")
        self.assertEqual(word, "SLACK")
        return json.loads(Path(path).read_text())["events"]

    def test_unset_line_changes_nothing(self):
        for md in (SLACK_MD.format(tmp=self.tmp),
                   SLACK_MD.format(tmp=self.tmp) + "- Slack poll channels: <C0XXXXXXX, #channel-name>\n"):
            self.cfg_path.write_text(md)
            self.assertEqual(W.load_slack_config(self.cfg_path)["channels"], [])
            _, prompt = self.poll([])
            self.assertIn("Watched channels: none", prompt)
            self.assertNotIn("{{", prompt)

    def test_channels_line_reaches_the_prompt(self):
        self.assertEqual(W.load_slack_config(self.cfg_path)["channels"], ["C0WATCH", "#other-room"])
        _, prompt = self.poll([])
        self.assertIn("Watched channels: C0WATCH, #other-room", prompt)
        self.assertIn("slack_read_channel", prompt)
        oldest = int(W.NOW().timestamp()) - 15 * 60 - int(W.SLACK_CHANNEL_THREAD_LOOKBACK.total_seconds())
        self.assertIn(str(oldest), prompt)  # older parents are read too, so new replies on them are found

    def test_channel_message_with_no_mention_is_reported(self):
        out, _ = self.poll([chan("1.1"), chan("1.2", thread_ts="1.0")])
        self.assertEqual([(e["ts"], e["kind"]) for e in self.reported(out)], [("1.1", "channel"), ("1.2", "channel")])
        self.assertEqual(json.loads(self.state.read_text())["seen"], ["C0WATCH:1.1", "C0WATCH:1.2"])

    def test_own_messages_are_skipped(self):
        out, _ = self.poll([chan("1.1", author_id="U0SELF")])
        self.assertEqual(out, "NOTHING")

    def test_quiet_hint_does_not_silence_a_human_in_a_watched_channel(self):
        self.cfg_path.write_text(self.md + "- Slack poll quiet: ack, bot, fyi\n")
        out, _ = self.poll([chan("1.1", hint="fyi"), chan("1.2", hint="ack"), chan("1.3", hint="bot")])
        self.assertEqual([e["ts"] for e in self.reported(out)], ["1.1", "1.2"])
        self.assertEqual([json.loads(l)["ts"] for l in self.digest.read_text().splitlines()], ["1.3"])

    def test_quiet_hint_does_not_silence_other_kinds_in_a_watched_channel(self):
        self.cfg_path.write_text(self.md + "- Slack poll quiet: ack, bot, fyi\n")
        out, _ = self.poll([chan("1.1", hint="fyi", kind="thread-reply"), chan("1.2", hint="ack", kind="keyword"),
                            chan("1.3", hint="fyi", kind="user-group", channel_id="C0OTHER", channel_name="other-room"),
                            chan("1.4", hint="bot", kind="thread-reply"),
                            chan("1.5", hint="fyi", kind="thread-reply", channel_id="C0ELSE", channel_name="else")])
        self.assertEqual([e["ts"] for e in self.reported(out)], ["1.1", "1.2", "1.3"])
        self.assertEqual([json.loads(l)["ts"] for l in self.digest.read_text().splitlines()], ["1.4", "1.5"])

    def test_no_duplicate_when_also_a_mention(self):
        out, _ = self.poll([chan("1.1"), chan("1.1", kind="mention"), chan("1.2")])
        self.assertEqual([(e["ts"], e["kind"]) for e in self.reported(out)], [("1.1", "mention"), ("1.2", "channel")])
        out, _ = self.poll([chan("1.1", kind="mention")])
        self.assertEqual(out, "NOTHING")  # seen state covers both kinds

    def test_ignore_line_still_applies(self):
        self.cfg_path.write_text(self.md.replace("Slack poll ignore: C0NOISE", "Slack poll ignore: C0NOISE, #watched"))
        out, _ = self.poll([chan("1.1")])
        self.assertEqual(out, "NOTHING")


class SplitConfigTests(unittest.TestCase):
    """No --config and no WAIT_FOR_CONFIG: read ~/.claude/CLAUDE.md plus ~/.claude/config/*.md."""

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.home = Path(td.name)
        (self.home / ".claude" / "config").mkdir(parents=True)
        p = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("WAIT_FOR_CONFIG", None)
        p = mock.patch.object(W.Path, "home", classmethod(lambda cls: self.home))
        p.start()
        self.addCleanup(p.stop)

    def write(self, rel, text):
        (self.home / ".claude" / rel).write_text(text)

    def test_reads_sections_from_config_files(self):
        self.write("config/board.md", "# Board config\n\n### Work board (`board` skill)\n- Slack user id: U0SELF\n")
        self.write("config/watch.md", "### Watches\n- Connectors: slack mcp__slack__\n- Slack poll: on\n"
                                      "- Deploy rules:\n  - acme/app: release-tag\n")
        cfg = W.load_slack_config()
        self.assertEqual((cfg["user"], cfg["prefix"]), ("U0SELF", "mcp__slack__"))
        self.assertEqual(W.load_config()["deploy_rules"], {"acme/app": {"type": "release-tag"}})

    def test_placeholder_in_config_file_does_not_hide_claude_md_value(self):
        self.write("CLAUDE.md", "### Work board\n- Slack user id: U0SELF\n\n### Watches\n"
                                "- Connectors: slack mcp__real__\n- Slack poll: on\n- Slack poll model: sonnet\n")
        self.write("config/watch.md", "### Watches\n- Connectors: slack <prefix>\n- Slack poll model: <haiku|sonnet>\n")
        cfg = W.load_slack_config()
        self.assertEqual((cfg["prefix"], cfg["model"]), ("mcp__real__", "sonnet"))

    def test_config_file_value_wins_and_sections_do_not_run_across_files(self):
        self.write("CLAUDE.md", "### Work board\n- Slack user id: U0SELF\n\n### Watches\n"
                                "- Connectors: slack mcp__a__\n- Slack poll: on\n- Slack poll model: sonnet")
        self.write("config/watch.md", "- Slack poll model: opus\n### Watches\n- Slack poll model: haiku\n")
        self.assertEqual(W.load_slack_config()["model"], "haiku")
        self.write("config/watch.md", "- Slack poll model: opus\n")  # outside any section: ignored
        self.assertEqual(W.load_slack_config()["model"], "sonnet")

    def test_no_config_anywhere_exits_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = W.main(["deploy", "acme/app", "s1"])
        self.assertEqual(rc, 2)
        self.assertIn("cannot read config", err.getvalue())


if __name__ == "__main__":
    unittest.main()
