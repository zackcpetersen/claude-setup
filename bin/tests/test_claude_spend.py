"""Tests for bin/claude-spend, on a tiny fake transcript tree. Run: python3 -m unittest bin/tests/test_claude_spend.py"""

import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

BIN = Path(__file__).resolve().parent.parent
_loader = importlib.machinery.SourceFileLoader("claude_spend", str(BIN / "claude-spend"))
_spec = importlib.util.spec_from_loader("claude_spend", _loader)
S = importlib.util.module_from_spec(_spec)
_loader.exec_module(S)

PRICES = {"models": {
    "m-test": {"input": 10.0, "output": 100.0, "cache_write_5m": 12.5, "cache_write_1h": 20.0, "cache_read": 1.0},
    "m-adv": {"input": 20.0, "output": 200.0, "cache_write_5m": 25.0, "cache_write_1h": 40.0, "cache_read": 2.0},
}}
M = 1_000_000


def line(msgid, reqid, out, ts="2026-01-05T12:00:00Z", model="m-test", iterations=None, sidechain=False):
    usage = {"input_tokens": M, "output_tokens": out, "cache_read_input_tokens": 0}
    if iterations:
        usage["iterations"] = iterations
    return json.dumps({"timestamp": ts, "sessionId": "sess1", "requestId": reqid, "isSidechain": sidechain,
                       "message": {"id": msgid, "model": model, "usage": usage}})


class ClaudeSpendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name) / "projects"
        (root / "proj" / "sess1" / "subagents").mkdir(parents=True)
        # Main file: one streamed message written twice (partial, then final), plus an advisor iteration.
        adv = [{"type": "advisor_message", "model": "m-adv", "input_tokens": M, "output_tokens": 0}]
        (root / "proj" / "sess1.jsonl").write_text("\n".join([
            line("a", "r1", 10),
            line("a", "r1", 500_000),
            line("b", "r2", 0, iterations=adv),
        ]) + "\n")
        # Subagent file.
        (root / "proj" / "sess1" / "subagents" / "agent-1.jsonl").write_text(line("c", "r3", 0) + "\n")
        # Its meta holds a name and description that must never reach dashboard output.
        (root / "proj" / "sess1" / "subagents" / "agent-1.meta.json").write_text(json.dumps(
            {"agentType": "general-purpose", "isBuiltIn": True, "description": "Fresh review of SECRETPROJ-9"}))
        self.root = root
        self.prices = tmp_prices = Path(self.tmp.name) / "prices.json"
        tmp_prices.write_text(json.dumps(PRICES))

    def run_cli(self, *args):
        out = io.StringIO()
        env = {"CLAUDE_SPEND_PRICES": str(self.prices)}
        with mock.patch.dict(os.environ, env), mock.patch.object(S, "ROOT", str(self.root)), \
                contextlib.redirect_stdout(out):
            S.main(["--since", "2026-01-05", "--until", "2026-01-05", "--tz", "UTC", "--json", *args])
        return json.loads(out.getvalue())

    def test_dedupe_keeps_final_streamed_copy(self):
        d = self.run_cli()
        # a (final copy only): 1M in + 0.5M out; b: 1M in + 1M advisor in; c (subagent): 1M in.
        self.assertEqual(d["total"]["input"], 4 * M)
        self.assertEqual(d["total"]["output"], 500_000)

    def test_totals_in_dollars_include_advisor_at_advisor_price(self):
        d = self.run_cli()
        # 3M main input at $10 = 30; 0.5M output at $100 = 50; advisor 1M input at $20 = 20.
        self.assertAlmostEqual(d["total"]["usd"], 100.0)

    def test_split_separates_main_sub_and_advisor(self):
        d = self.run_cli("--split")
        self.assertEqual(set(d["rows"]), {"2026-01-05 [main]", "2026-01-05 [sub]", "2026-01-05 [advisor]"})
        self.assertAlmostEqual(d["rows"]["2026-01-05 [sub]"]["usd"], 10.0)
        self.assertAlmostEqual(d["rows"]["2026-01-05 [advisor]"]["usd"], 20.0)

    def test_timezone_moves_the_day(self):
        # 12:00 UTC is still Jan 5 in UTC but already Jan 6 in Auckland (UTC+13 in January).
        tz = ZoneInfo("Pacific/Auckland")
        recs = S.records(datetime.date(2026, 1, 6), datetime.date(2026, 1, 6), tz, str(self.root))
        self.assertEqual({r["day"] for r in recs}, {datetime.date(2026, 1, 6)})
        recs = S.records(datetime.date(2026, 1, 5), datetime.date(2026, 1, 5), tz, str(self.root))
        self.assertEqual(recs, [])

    def test_unpriced_model_has_no_dollar_figure(self):
        self.assertIsNone(S.cost_of(PRICES["models"], "m-unknown", {k: 1 for k in S.FIELDS}))

    def test_own_prices_win_over_the_repo_example(self):
        with mock.patch.dict(os.environ, {"CLAUDE_SPEND_PRICES": str(self.prices)}):
            self.assertEqual(S.prices_path(), str(self.prices))
        with mock.patch.dict(os.environ, {"CLAUDE_SPEND_PRICES": str(self.prices) + ".missing", "HOME": self.tmp.name}):
            self.assertTrue(S.prices_path().endswith("claude-spend-prices.example.json"))

    def test_by_role_splits_orchestrator_subagent_and_advisor(self):
        d = self.run_cli("--by", "role")
        self.assertAlmostEqual(d["rows"]["orchestrator"]["usd"], 70.0)
        self.assertAlmostEqual(d["rows"]["reviewer"]["usd"], 10.0)
        self.assertAlmostEqual(d["rows"]["advisor"]["usd"], 20.0)


class RoleTests(unittest.TestCase):
    def role(self, **meta):
        meta.setdefault("isBuiltIn", "name" not in meta)
        return S.role_of(meta)

    def test_name_wins_over_description(self):
        self.assertEqual(self.role(name="DE-1-implementer", agentType="DE-1-implementer", description="Fix review notes"), "implementer")

    def test_named_roles(self):
        cases = {"DE-1-planner": "planner", "DE-1-pr": "pr", "DE-1-p4-pr": "pr", "DE-1-prB-reviewer": "reviewer",
                 "DE-1-delta-review": "reviewer", "DE-1-prB-adversary": "reviewer", "board-writer-1150": "upkeep",
                 "status-publisher-2": "upkeep", "standup-builder": "upkeep", "tracker-status": "research",
                 "email-status": "research", "spend-tally": "other"}
        for name, want in cases.items():
            with self.subTest(name=name):
                self.assertEqual(self.role(name=name, agentType=name), want)

    def test_unnamed_runs_use_type_then_description(self):
        self.assertEqual(self.role(agentType="Explore", description="Plan the work"), "research")
        self.assertEqual(self.role(agentType="Plan"), "planner")
        self.assertEqual(self.role(agentType="general-purpose", description="Self review PR 20966"), "reviewer")
        self.assertEqual(self.role(agentType="general-purpose", description="Ship DE-1 PR1 and PR2"), "pr")
        self.assertEqual(self.role(agentType="general-purpose", description="Email status gatherer"), "research")
        self.assertEqual(self.role(agentType="general-purpose", description="Stance ticket re-dating"), "other")
        self.assertEqual(self.role(agentType="general-purpose"), "other")

    def test_fork_takes_its_parents_role(self):
        parent = {"name": "DE-1-implementer", "agentType": "DE-1-implementer", "isBuiltIn": False}
        self.assertEqual(S.role_of({"agentType": "fork", "description": "Fetch reviewer report"}, "", parent), "implementer")

    def test_file_name_is_the_fallback_without_meta(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "agent-aDE-1-reviewer-0123456789abcdef.jsonl")
            self.assertEqual(S.subagent_role(p), "reviewer")
            self.assertEqual(S.subagent_role(os.path.join(d, "agent-a0123456789abcdef.jsonl")), "other")


def rec(day, model="m-test", role="orchestrator", run=None, inp=M, adv=None, hour=12):
    ts = datetime.datetime(day.year, day.month, day.day, hour, tzinfo=datetime.timezone.utc)
    t = {"input": inp, "output": 0, "cache_write_5m": 0, "cache_write_1h": 0, "cache_read": 0}
    return {"day": day, "ts": ts, "model": model, "kind": "sub" if run else "main", "role": role, "run": run,
            "session": "s", "project": "p", "tokens": t, "cost": None, "key": (None, None), "adv": adv or []}


class DashboardTests(unittest.TestCase):
    D = datetime.date
    PR = PRICES["models"]

    def test_windows_reconcile_and_week_reaches_into_last_month(self):
        # 2026-01-03 is a Saturday, so the week starts Monday 2025-12-29, before the month does.
        adv = [("m-adv", {"input": M, "output": 0, "cache_write_5m": 0, "cache_write_1h": 0, "cache_read": 0})]
        recs = [rec(self.D(2025, 12, 29)), rec(self.D(2026, 1, 2), role="reviewer", run="/x/agent-1.jsonl", adv=adv),
                rec(self.D(2026, 1, 3), model="m-adv", role="implementer", run="/x/agent-2.jsonl")]
        d = S.dashboard(recs, self.PR, self.D(2026, 1, 3), limit=100)
        w = d["windows"]
        self.assertEqual((w["today"]["usd"], w["week"]["usd"], w["month"]["usd"]), (20.0, 60.0, 50.0))
        # Past advisor cost stays in the one total, filed under "other"; no advisor field or label is left.
        self.assertEqual([x for x in w["month"]["by_role"] if x["key"] == "other"], [{"key": "other", "usd": 20.0}])
        self.assertNotIn("advisor", json.dumps(d).lower())
        self.assertEqual(w["week"]["from"], "2025-12-29")
        for k in w:
            self.assertAlmostEqual(sum(x["usd"] for x in w[k]["by_role"]), w[k]["usd"])
            self.assertAlmostEqual(sum(x["usd"] for x in w[k]["by_model"]), w[k]["usd"])
        self.assertEqual([x["date"] for x in d["daily"]], ["2026-01-01", "2026-01-02", "2026-01-03"])
        self.assertEqual(w["month"]["agent_runs"], 2)

    def test_projection_uses_the_one_total(self):
        adv = [("m-adv", {"input": 10 * M, "output": 0, "cache_write_5m": 0, "cache_write_1h": 0, "cache_read": 0})]
        d = S.dashboard([rec(self.D(2026, 1, 10), adv=adv)], self.PR, self.D(2026, 1, 10), limit=600)
        self.assertEqual(d["month"]["month_to_date"], 210.0)
        self.assertEqual(d["month"]["projected"], 651.0)
        self.assertTrue(d["month"]["over_limit"])

    def test_top_runs_are_labeled_by_role_only(self):
        recs = [rec(self.D(2026, 1, 5), role="reviewer", run="/proj/SECRETPROJ/agent-aSECRET-name-0123456789abcdef.jsonl", inp=3 * M)]
        d = S.dashboard(recs, self.PR, self.D(2026, 1, 5))
        self.assertEqual(d["top_runs_today"][0]["role"], "reviewer")
        self.assertTrue(d["top_runs_today"][0]["label"].startswith("Reviewer run"))
        self.assertEqual(d["agent_runs_today"], 1)
        self.assertNotIn("SECRET", json.dumps(d))

    def test_cli_output_never_carries_names_descriptions_or_sessions(self):
        t = ClaudeSpendTests("test_by_role_splits_orchestrator_subagent_and_advisor")
        t.setUp()
        try:
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"CLAUDE_SPEND_PRICES": str(t.prices)}), \
                    mock.patch.object(S, "ROOT", str(t.root)), \
                    contextlib.redirect_stdout(out):
                S.main(["--dashboard-json", "--tz", "UTC", "--today", "2026-01-05", "--limit", "500"])
            text = out.getvalue()
            d = json.loads(text)
            self.assertAlmostEqual(d["windows"]["today"]["usd"], 100.0)
            self.assertEqual(d["month"]["limit"], 500.0)
            for leak in ("SECRETPROJ", "Fresh review", "sess1", "\"proj\"", "/proj", "agent-1"):
                self.assertNotIn(leak, text)
        finally:
            t.doCleanups()

    def test_limit_precedence(self):
        with mock.patch.dict(os.environ, {"CLAUDE_SPEND_LIMIT": "300"}):
            self.assertEqual(S.monthly_limit("200", {"monthly_limit": 100}), 200.0)
            self.assertEqual(S.monthly_limit(None, {"monthly_limit": 100}), 300.0)
        with mock.patch.dict(os.environ, {"CLAUDE_SPEND_LIMIT": ""}):
            self.assertEqual(S.monthly_limit(None, {"monthly_limit": 100}), 100.0)
            self.assertIsNone(S.monthly_limit(None, {"monthly_limit": None}))


class CompactionAndAnchorTests(unittest.TestCase):
    D = datetime.date
    PR = PRICES["models"]

    def test_compaction_calls_in_record_files_count_as_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "projects"
            mc = root / "proj" / "sess1" / "subagents" / "model-calls"
            mc.mkdir(parents=True)
            call = {"type": "model_call", "sent": {"model": "m-test"},
                    "came": {"message": {"usage": {"input_tokens": M, "output_tokens": 0}}}}
            lines = [{"timestamp": "2026-01-05T12:00:00Z", "sessionId": "sess1", "attachment": call},
                     {"timestamp": "2026-01-05T13:00:00Z", "sessionId": "sess1", "attachment": call},
                     {"timestamp": "2026-01-05T14:00:00Z", "attachment": {"type": "other"}}]
            (mc / "calls.jsonl.record").write_text("\n".join(json.dumps(x) for x in lines) + "\nnot json\n")
            recs = list(S.records(self.D(2026, 1, 5), self.D(2026, 1, 5), datetime.timezone.utc, root=str(root)))
        self.assertEqual(len(recs), 2)
        self.assertEqual({r["kind"] for r in recs}, {"main"})
        self.assertEqual({r["model"] for r in recs}, {"m-test"})

    def test_compaction_call_already_in_a_transcript_counts_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "projects"
            mc = root / "proj" / "sess1" / "subagents" / "model-calls"
            mc.mkdir(parents=True)
            (root / "proj" / "sess1.jsonl").write_text(line("m1", "rq-logged", 0) + "\n")
            def call(req):
                return {"timestamp": "2026-01-05T12:30:00Z", "attachment": {"type": "model_call", "sent": {"model": "m-test"},
                        "came": {"requestId": req, "usage": {"input_tokens": M, "output_tokens": 0}}}}
            lines = [call("rq-logged"), call("rq-solo"), call("rq-solo")]
            (mc / "calls.jsonl.record").write_text("\n".join(json.dumps(x) for x in lines) + "\n")
            recs = list(S.records(self.D(2026, 1, 5), self.D(2026, 1, 5), datetime.timezone.utc, root=str(root)))
        self.assertEqual(sorted(r["key"][1] for r in recs), ["rq-logged", "rq-solo"])

    def test_plan_anchor_parsing(self):
        now = datetime.datetime(2026, 1, 20, tzinfo=datetime.timezone.utc)
        a = S.plan_anchor({"plan_screen": {"amount": 1234.56, "as_of": "2026-01-15T09:45:00-08:00"}}, now=now)
        self.assertEqual(a[0], 1234.56)
        self.assertEqual(a[1].utcoffset(), datetime.timedelta(hours=-8))
        self.assertIsNotNone(S.plan_anchor({"plan_screen": {"amount": "5", "as_of": "2026-01-15T09:45:00"}}, now=now)[1].tzinfo)
        self.assertEqual(S.plan_anchor({"plan_screen": {"amount": 0, "as_of": "2026-01-15"}}, now=now)[0], 0.0)
        for bad in (None, {}, {"plan_screen": None}, {"plan_screen": {"amount": 5}},
                    {"plan_screen": {"amount": "x", "as_of": "2026-01-15"}},
                    {"plan_screen": {"amount": float("nan"), "as_of": "2026-01-15"}},
                    {"plan_screen": {"amount": float("inf"), "as_of": "2026-01-15"}},
                    {"plan_screen": {"amount": -1, "as_of": "2026-01-15"}},
                    {"plan_screen": {"amount": True, "as_of": "2026-01-15"}},
                    {"plan_screen": {"amount": 5, "as_of": "2026-01-21T00:00:00Z"}},  # in the future
                    {"plan_screen": {"amount": 5, "as_of": "yesterday"}}):
            self.assertIsNone(S.plan_anchor(bad, now=now), bad)

    def test_headline_is_anchor_plus_spend_after_it(self):
        when = datetime.datetime(2026, 1, 10, 12, 30, tzinfo=datetime.timezone.utc)
        adv = [("m-adv", {"input": M, "output": 0, "cache_write_5m": 0, "cache_write_1h": 0, "cache_read": 0})]
        recs = [rec(self.D(2026, 1, 10), hour=9), rec(self.D(2026, 1, 10), hour=14, adv=adv)]
        d = S.dashboard(recs, self.PR, self.D(2026, 1, 10), anchor=(100.0, when), tz=datetime.timezone.utc)
        m = d["month"]
        self.assertEqual(m["month_to_date"], 40.0)
        self.assertEqual(m["since_anchor"], 30.0)  # past advisor cost after the anchor counts too
        self.assertEqual(m["plan_view"], 130.0)
        self.assertEqual(m["projected"], 403.0)
        self.assertEqual(m["plan_anchor"], {"amount": 100.0, "as_of": "2026-01-10T12:30+00:00"})

    def test_anchor_is_shown_and_judged_in_the_dashboard_zone(self):
        la = ZoneInfo("America/Los_Angeles")
        when = datetime.datetime(2026, 1, 10, 20, 30, tzinfo=datetime.timezone.utc)
        m = S.dashboard([rec(self.D(2026, 1, 10))], self.PR, self.D(2026, 1, 10), anchor=(5.0, when), tz=la)["month"]
        self.assertEqual(m["plan_anchor"]["as_of"], "2026-01-10T12:30-08:00")

    def test_anchor_just_after_utc_midnight_on_the_1st_is_last_month_out_west(self):
        # 02:00 UTC on Jan 1 is still Dec 31 in Los Angeles: that figure covers December, so it is dropped.
        when = datetime.datetime(2026, 1, 1, 2, tzinfo=datetime.timezone.utc)
        la = ZoneInfo("America/Los_Angeles")
        dec31 = rec(self.D(2025, 12, 31), hour=3)  # 19:00 Dec 31 local, after the anchor
        dec31["ts"] = datetime.datetime(2026, 1, 1, 3, tzinfo=datetime.timezone.utc).astimezone(la)
        recs = [dec31, rec(self.D(2026, 1, 2))]
        m = S.dashboard(recs, self.PR, self.D(2026, 1, 2), anchor=(999.0, when), tz=la)["month"]
        self.assertIsNone(m["plan_anchor"])
        self.assertEqual(m["plan_view"], 10.0)
        # In a UTC dashboard the anchor is this month, and only spend from the 1st on is added to it.
        m = S.dashboard(recs, self.PR, self.D(2026, 1, 2), anchor=(999.0, when), tz=datetime.timezone.utc)["month"]
        self.assertEqual(m["since_anchor"], 10.0)
        self.assertEqual(m["plan_view"], 1009.0)

    def test_anchor_from_another_month_is_ignored(self):
        old = (999.0, datetime.datetime(2025, 12, 31, 12, tzinfo=datetime.timezone.utc))
        m = S.dashboard([rec(self.D(2026, 1, 10))], self.PR, self.D(2026, 1, 10), anchor=old, tz=datetime.timezone.utc)["month"]
        self.assertEqual(m["plan_view"], 10.0)
        self.assertIsNone(m["plan_anchor"])
        self.assertIsNone(m["since_anchor"])

if __name__ == "__main__":
    unittest.main()
