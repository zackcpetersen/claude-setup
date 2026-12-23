"""End-to-end tests for build.py on fixtures. Run: python3 -m unittest discover -s skills/project-status/tests"""

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
REPO = SKILL.parent.parent
BUILD = SKILL / "build.py"
FIX = HERE / "fixtures" / "home"
NOW = "2026-01-14T18:00:00Z"
# Builds look for claude-spend on PATH; keep every test off this machine's real transcripts.
os.environ["STATUS_SPEND_CMD"] = ""


def page_data(html):
    m = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.home = self.dir / "home"
        shutil.copytree(FIX, self.home)
        self.out = self.dir / "out.html"

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, data, *extra):
        r = subprocess.run([sys.executable, str(BUILD), str(data), str(self.out), *extra], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r, self.out.read_text()

    def test_fixture_home_builds(self):
        r, html = self.build(self.home / "projects.json", "--config", str(self.home / "config.json"), "--home", str(self.home),
                             "--now", NOW, "--no-state")
        for marker in ("__TITLE__", "/*__CSS__*/", "/*__THEME__*/", "/*__JS__*/", "__DATA__"):
            self.assertNotIn(marker, html)
        self.assertIn("<title>Sam's Status and Plans</title>", html)
        self.assertIn("--canvas:#E9EEF2", html)
        self.assertNotIn("</script> today", html)
        d = page_data(html)
        bands = [i["band"] for i in d["inbox"]["items"]]
        self.assertEqual(bands, sorted(bands))
        self.assertEqual(d["today"], "2026-01-14")
        self.assertEqual(d["config"]["inbox"], {"cap": 3, "home_count": 2})
        self.assertNotIn("unsure", d)
        self.assertIn("Sign off the rollback plan </script> today.", [i["title"] for i in d["inbox"]["items"]])
        merged = [i for i in d["inbox"]["items"] if i["id"] == "gh:acme/billing#91"]
        self.assertEqual(len(merged), 1)
        self.assertEqual((merged[0]["title"], merged[0]["kind"]), ("Merge the region 3 cutover.", "merge"))
        self.assertEqual([s["state"] for s in d["sources"]], ["ok", "ok", "ok", "ok", "ok"])
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertNotIn("motion", d["config"])  # unset: the page falls back to "lively"
        self.assertEqual(d["sources"][-1]["name"], "stats")
        self.assertEqual(d["strip"]["next_meeting"]["time"], "15:00")
        self.assertIn("inbox items", r.stdout)

    def test_motion_setting_reaches_the_page(self):
        cfg = json.loads((self.home / "config.json").read_text())
        cfg["motion"] = "calm"
        (self.home / "config.json").write_text(json.dumps(cfg))
        r, html = self.build(self.home / "projects.json", "--config", str(self.home / "config.json"), "--home", str(self.home),
                             "--now", NOW, "--no-state")
        self.assertEqual(page_data(html)["config"]["motion"], "calm")

    def test_sample_without_home_writes_no_state(self):
        before = set(p for p in SKILL.rglob("*"))
        _, html = self.build(SKILL / "sample-data.json")
        d = page_data(html)
        self.assertEqual(d["sources"][1]["state"], "missing")
        self.assertEqual(set(p for p in SKILL.rglob("*")), before)
        self.assertFalse(any(SKILL.rglob("build.json")))

    def test_sample_home_builds(self):
        self.build(SKILL / "sample-data.json", "--home", str(SKILL / "sample-home"), "--no-state", "--now", "2026-01-12T18:00:00Z")
        self.assertFalse((SKILL / "sample-home" / "state").exists())

    def test_old_style_projects_file_builds(self):
        old = self.dir / "old.json"
        old.write_text(json.dumps({"as_of": "2026-01-12T17:00Z", "projects": [
            {"id": "a", "name": "A", "progress_pct": 10, "needs_me": [{"ask": "Do it", "ticket": "ENG-1", "due": "2026-01-15"}]}],
            "waiting_on": [{"person": "Ana", "what": "x", "project_id": "a", "since": "2026-01-02", "nudge_due": "2026-01-12"}]}))
        _, html = self.build(old, "--now", NOW)
        self.assertEqual(len(page_data(html)["inbox"]["items"]), 2)

    def test_broken_inbox_and_feed_mark_failing(self):
        (self.home / "inbox.json").write_text("{not json")
        (self.home / "feeds" / "github.json").write_text("")
        r, html = self.build(self.home / "projects.json", "--home", str(self.home), "--now", NOW, "--no-state")
        states = {s["name"]: s["state"] for s in page_data(html)["sources"]}
        self.assertEqual((states["session"], states["github"], states["slack"]), ("failing", "failing", "ok"))
        self.assertIn("warning", r.stderr)

    def test_no_state_flag(self):
        state = self.home / "state" / "build.json"
        self.build(self.home / "projects.json", "--home", str(self.home), "--now", NOW, "--no-state")
        self.assertFalse(state.exists())
        self.build(self.home / "projects.json", "--home", str(self.home), "--now", NOW)
        saved = json.loads(state.read_text())
        self.assertEqual(saved["date"], "2026-01-14")
        self.assertIn("gh:acme/billing#91", saved["open"])
        before = state.read_text()
        self.build(self.home / "projects.json", "--home", str(self.home), "--now", "2026-01-14T19:00:00Z", "--no-state")
        self.assertEqual(state.read_text(), before)

    # ---------- summary, expected hero and pin ----------

    def build_raw(self, data, *extra):
        return subprocess.run([sys.executable, str(BUILD), str(data), str(self.out), *extra], capture_output=True, text=True)

    def home_args(self, *extra):
        return (self.home / "projects.json", "--config", str(self.home / "config.json"), "--home", str(self.home),
                "--now", NOW, *extra)

    def test_summary_prints_hero_up_next_counts(self):
        r, html = self.build(*self.home_args("--no-state", "--summary"))
        f = page_data(html)["focus"]
        lines = r.stdout.splitlines()
        self.assertTrue(lines[0].startswith("hero: " + f["hero"]["title"]), lines[0])
        self.assertTrue(lines[1].startswith("up next: 1. " + f["up_next"][0]["title"]), lines[1])
        self.assertEqual(lines[2], f"counts: {f['needs']} need you, ~{f['minutes']} min, {f['late']} late, "
                                   f"{len(f['running'])} running, {len(f['wins'])} wins today")

    def test_expect_hero_match_builds(self):
        _, html = self.build(*self.home_args("--no-state"))
        title = page_data(html)["focus"]["hero"]["title"]
        self.out.unlink()
        r = self.build_raw(*self.home_args("--no-state", "--expect-hero", title[3:12].upper()))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.out.exists())

    def test_expect_hero_mismatch_exits_3_and_writes_nothing(self):
        state = self.home / "state" / "build.json"
        before = state.read_bytes() if state.exists() else None
        r = self.build_raw(*self.home_args("--expect-hero", "no such item"))
        self.assertEqual(r.returncode, 3)
        self.assertIn('hero mismatch: expected "no such item"', r.stdout)
        self.assertIn("expected item is not open", r.stdout)
        self.assertFalse(self.out.exists())
        self.assertEqual(state.read_bytes() if state.exists() else None, before)

    def test_expect_hero_mismatch_keeps_an_existing_page(self):
        self.out.write_text("last published page")
        r = self.build_raw(*self.home_args("--no-state", "--expect-hero", "no such item"))
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.out.read_bytes(), b"last published page")

    def test_expect_hero_reason_for_late_outranking(self):
        data = self.dir / "d.json"
        data.write_text(json.dumps({"projects": [{"id": "a", "name": "A", "needs_me": [
            {"ask": "Sign the late form", "due": "2026-01-12"}, {"ask": "Book travel"}]}]}))
        r = self.build_raw(data, "--now", NOW, "--expect-hero", "travel")
        self.assertEqual(r.returncode, 3)
        self.assertIn("built hero is late (2 days late)", r.stdout)

    def test_expect_hero_none(self):
        data = self.dir / "d.json"
        data.write_text(json.dumps({"projects": [{"id": "a", "name": "A"}]}))
        r = self.build_raw(data, "--now", NOW, "--expect-hero", "none")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("hero: none", r.stdout)

    def test_pinned_hero_data_and_eyebrow(self):
        data = self.dir / "d.json"
        data.write_text(json.dumps({"projects": [{"id": "a", "name": "A", "needs_me": [
            {"ask": "Sign the late form", "due": "2026-01-12"}, {"ask": "Book travel", "pin": True}]}]}))
        r, html = self.build(data, "--now", NOW, "--summary")
        self.assertTrue(page_data(html)["focus"]["hero"]["pin"])
        self.assertIn("'Pinned'", html)
        self.assertIn("hero: Book travel [pinned] (A)", r.stdout)

    def fixture_build(self, *extra):
        return self.build(self.home / "projects.json", "--config", str(self.home / "config.json"), "--home", str(self.home),
                          "--now", NOW, "--no-state", *extra)

    def test_dashboard_data_in_fixture_build(self):
        r, html = self.fixture_build()
        d = page_data(html)
        for k in ("timeline", "pipeline", "waiting", "delivered", "jobs", "stats", "unlinked"):
            self.assertIn(k, d)
        self.assertEqual(d["jobs"]["billing-migration"][0]["eta"], "2026-01-22")
        self.assertIn("job", [e["kind"] for e in d["timeline"]["events"]])
        self.assertTrue(any(e["late"] and e["project_id"] == "search-revamp" for e in d["timeline"]["events"]))
        self.assertEqual([s["n"] for s in d["pipeline"]["stages"]], [1, 1, 1, 1])
        self.assertEqual(len(d["waiting"]["rows"]), 2)
        self.assertEqual([x["title"] for x in d["delivered"]], ["Confirm Ana got the export"])
        self.assertEqual(d["stats"]["login"], "sam")
        self.assertIn("stats ok", r.stdout)

    def test_no_stats_file(self):
        (self.home / "feeds" / "stats.json").unlink()
        _, html = self.fixture_build()
        d = page_data(html)
        self.assertIsNone(d["stats"])
        self.assertNotIn("stats", [s["name"] for s in d["sources"]])

    def test_broken_stats_file_marks_failing(self):
        (self.home / "feeds" / "stats.json").write_text("{nope")
        _, html = self.fixture_build()
        states = {s["name"]: s["state"] for s in page_data(html)["sources"]}
        self.assertEqual(states["stats"], "failing")

    def test_sample_without_home_has_timeline_only(self):
        _, html = self.build(SKILL / "sample-data.json", "--now", "2026-01-12T18:00:00Z")
        d = page_data(html)
        self.assertIsNone(d["pipeline"])
        self.assertIsNone(d["stats"])
        self.assertTrue(d["timeline"]["events"])

    def test_ticket_keys_link_with_tracker_url(self):
        _, html = self.fixture_build()
        d = page_data(html)
        ask = d["projects"][0]["needs_me"][0]
        self.assertEqual(ask["ticket_parts"], [{"text": "ENG-142", "url": "https://tracker.example.com/browse/ENG-142"}])
        self.assertNotIn("ENG-142", [u["text"] for u in d["unlinked"]])

    def test_unlinked_mention_warns_without_tracker_url(self):
        cfg = json.loads((self.home / "config.json").read_text())
        del cfg["tracker_url"]
        (self.home / "config.json").write_text(json.dumps(cfg))
        r, html = self.fixture_build()
        self.assertIn("ENG-142", [u["text"] for u in page_data(html)["unlinked"]])
        self.assertIn("warning: unlinked mention ENG-142", r.stderr)

    def test_page_is_one_focus_screen(self):
        _, html = self.fixture_build()
        self.assertNotIn('id="rail"', html)
        self.assertIn('id="page"', html)
        self.assertIn('<meta charset="utf-8">', html)
        f = page_data(html)["focus"]
        for k in ("hero", "up_next", "running", "wins", "shelf", "shelf_meta", "tiles", "feed_note", "cap", "up_next_shown",
                  "late_items"):
            self.assertIn(k, f)
        self.assertIsNotNone(f["hero"])
        self.assertTrue(f["hero"]["action"])
        self.assertEqual(f["late"], len(f["late_items"]))
        # The GitHub page reads the pipeline and stats the build already carries.
        for k in ("pipeline", "stats", "feeds"):
            self.assertIn(k, page_data(html))

    def test_no_hardcoded_workspace_hosts(self):
        files = [p for p in SKILL.rglob("*") if p.is_file() and p.suffix in (".py", ".js", ".css", ".html", ".json", ".md")
                 and "fixtures" not in p.parts and p.name != "test_build.py"]
        files.append(REPO / "bin" / "eng-stats")
        bad = []
        for p in files:
            text = p.read_text() if p.exists() else ""
            for host in ("atlassian.net", "slack.com/archives", "notion.so", "notion.com"):
                for line in text.splitlines():
                    if host in line and "example" not in line and "FILL-IN" not in line and "acme" not in line:
                        bad.append(f"{p.name}: {host}")
        self.assertEqual(bad, [])


class Brand(unittest.TestCase):
    """The optional brand logo from config: inlined, cleaned, capped, and absent by default."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "out.html"

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, brand=None):
        cfg = {"title": "Example Status"}
        if brand is not None:
            cfg["brand"] = brand
        (self.dir / "config.json").write_text(json.dumps(cfg))
        r = subprocess.run([sys.executable, str(BUILD), str(SKILL / "sample-data.json"), str(self.out),
                            "--config", str(self.dir / "config.json"), "--now", NOW], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r, page_data(self.out.read_text())["config"]

    def decode(self, uri):
        return base64.b64decode(uri.split(",", 1)[1]).decode()

    def test_no_brand_means_no_brand_payload(self):
        _, cfg = self.build()
        self.assertNotIn("brand", cfg)
        _, cfg = self.build({"name": "Example Co"})
        self.assertNotIn("brand", cfg)

    def test_svg_logo_is_inlined_and_cleaned(self):
        (self.dir / "mark.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)" viewBox="0 0 10 10">'
                                           '<script>alert(2)</script><a href="javascript:alert(3)"><rect onclick=\'x()\' width="10" height="10"/></a>'
                                           '<foreignObject><div>hi</div></foreignObject></svg>')
        _, cfg = self.build({"logo": "mark.svg", "name": "Example Co"})
        b = cfg["brand"]
        self.assertTrue(b["logo"].startswith("data:image/svg+xml;base64,"))
        self.assertEqual(b["name"], "Example Co")
        svg = self.decode(b["logo"])
        for bad in ("onload", "onclick", "<script", "javascript:", "foreignObject"):
            self.assertNotIn(bad, svg)
        self.assertIn('<rect width="10" height="10"/>', svg)

    def test_dark_variant_and_png(self):
        (self.dir / "light.png").write_bytes(b"\x89PNG\r\n\x1a\nlight")
        (self.dir / "dark.png").write_bytes(b"\x89PNG\r\n\x1a\ndark")
        _, cfg = self.build({"logo": "light.png", "logo_dark": "dark.png"})
        self.assertTrue(cfg["brand"]["logo"].startswith("data:image/png;base64,"))
        self.assertNotEqual(cfg["brand"]["logo"], cfg["brand"]["logo_dark"])
        self.assertNotIn("name", cfg["brand"])

    def test_missing_variant_is_not_filled_from_the_other(self):
        (self.dir / "light.png").write_bytes(b"\x89PNG\r\n\x1a\nlight")
        _, cfg = self.build({"logo": "light.png"})
        self.assertIn("logo", cfg["brand"])
        self.assertNotIn("logo_dark", cfg["brand"])
        (self.dir / "dark.png").write_bytes(b"\x89PNG\r\n\x1a\ndark")
        _, cfg = self.build({"logo_dark": "dark.png"})
        self.assertIn("logo_dark", cfg["brand"])
        self.assertNotIn("logo", cfg["brand"])

    def test_non_utf8_svg_is_skipped(self):
        (self.dir / "latin.svg").write_bytes('<svg><title>caf\u00e9</title></svg>'.encode("latin-1"))
        r, cfg = self.build({"logo": "latin.svg"})
        self.assertNotIn("brand", cfg)
        self.assertIn("warning: brand logo latin.svg is not UTF-8 text", r.stderr)

    def test_relative_logo_resolves_next_to_a_symlinked_config(self):
        real = self.dir / "real"
        real.mkdir()
        (self.dir / "light.png").write_bytes(b"\x89PNG\r\n\x1a\nlight")
        (real / "config.json").write_text(json.dumps({"brand": {"logo": "light.png"}}))
        link = self.dir / "config-link.json"
        link.symlink_to(real / "config.json")
        r = subprocess.run([sys.executable, str(BUILD), str(SKILL / "sample-data.json"), str(self.out),
                            "--config", str(link), "--now", NOW], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("logo", page_data(self.out.read_text())["config"]["brand"])

    def test_bad_logos_warn_and_fall_back(self):
        (self.dir / "big.svg").write_text("<svg>" + "x" * 70000 + "</svg>")
        (self.dir / "notes.txt").write_text("hi")
        r, cfg = self.build({"logo": "big.svg", "logo_dark": "notes.txt"})
        self.assertNotIn("brand", cfg)
        self.assertIn("warning: brand logo big.svg is over 60 KB", r.stderr)
        self.assertIn("warning: brand logo notes.txt", r.stderr)
        r, cfg = self.build({"logo": "missing.svg"})
        self.assertNotIn("brand", cfg)
        self.assertIn("could not be read", r.stderr)


SPEND = {
    "generated_at": "2026-01-14T18:00:00+00:00", "today": "2026-01-14", "session": "sess-LEAKME",
    "windows": {k: {"from": "2026-01-01", "usd": 12.345, "agent_runs": 3,
                    "by_model": [{"key": "claude-opus-5-5", "usd": 12.345}, {"key": "<b>bad</b> model", "usd": 1}],
                    "by_role": [{"key": "reviewer", "usd": 7.0}, {"key": "LEAKME-role", "usd": 5.345}],
                    "avg_run_usd_by_role": [{"key": "reviewer", "runs": 2, "usd": 3.5}], "description": "LEAKME"}
                for k in ("today", "week", "month")},
    "daily": [{"date": "2026-01-14", "usd": 12.345, "note": "LEAKME"}],
    "token_shares": {"cache_read": {"usd_share": 0.4}, "input": {"usd_share": 0.6}},
    "top_runs_today": [{"role": "reviewer", "label": "LEAKME project run, started 09:15", "model": "claude-opus-5-5", "usd": 7.0}],
    "agent_runs_today": 3,
    "role_labels": {"reviewer": "Reviewer", "other": "Other <b>x</b>", "Bad-Key": "LEAKME"},
    "month": {"day": 14, "days_in_month": 31, "month_to_date": 10.0, "projected": 22.14, "limit": 100},
}


class Spend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "out.html"

    def tearDown(self):
        self.tmp.cleanup()

    def tool(self, body):
        p = self.dir / "fake-spend"
        p.write_text("#!" + sys.executable + "\nimport sys\n" + body + "\n")
        p.chmod(0o755)
        return str(p)

    def build(self, cmd):
        env = dict(os.environ, STATUS_SPEND_CMD=cmd)
        r = subprocess.run([sys.executable, str(BUILD), str(SKILL / "sample-data.json"), str(self.out), "--now", NOW],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r, self.out.read_text()

    def test_spend_is_whitelisted_into_the_page(self):
        r, html = self.build(self.tool("print(" + repr(json.dumps(SPEND)) + ")"))
        sp = page_data(html)["spend"]
        self.assertNotIn("LEAKME", html)
        self.assertNotIn("<b>bad</b>", html)
        self.assertEqual(sp["windows"]["today"]["usd"], 12.35)
        self.assertEqual([x["key"] for x in sp["windows"]["week"]["by_role"]], ["reviewer", "other"])
        self.assertEqual(sp["windows"]["month"]["by_model"][1]["key"], "unknown")
        self.assertEqual(sp["top_runs"], [{"role": "reviewer", "model": "claude-opus-5-5", "usd": 7.0, "start": "09:15"}])
        self.assertEqual(sp["month"]["limit"], 100.0)
        self.assertEqual(sp["shares"]["cache_read"], 0.4)
        self.assertEqual(sp["role_labels"], {"reviewer": "Reviewer", "other": "Other bx/b"})

    def test_old_advisor_fields_never_reach_the_page(self):
        # The advisor is switched off. An older claude-spend still sends advisor fields and labels: all dropped.
        old = json.loads(json.dumps(SPEND))
        for w in old["windows"].values():
            w.update({"usd_ex_advisor": 10.0, "advisor_usd": 2.345})
        old["daily"][0]["usd_ex_advisor"] = 10.0
        old["month"]["since_anchor_ex_advisor"] = 1.0
        old["role_labels"]["advisor"] = "Advisor"
        r, html = self.build(self.tool("print(" + repr(json.dumps(old)) + ")"))
        self.assertNotIn("advisor", html.lower())

    def test_plan_anchor_fields_pass_through_and_stay_safe(self):
        good = json.loads(json.dumps(SPEND))
        good["month"].update({"plan_anchor": {"amount": 1234.56, "as_of": "2026-01-15T09:45-08:00<script>", "x": "LEAKME"},
                              "since_anchor": 22.22, "plan_view": 1256.78})
        r, html = self.build(self.tool("print(" + repr(json.dumps(good)) + ")"))
        m = page_data(html)["spend"]["month"]
        self.assertEqual(m["plan_view"], 1256.78)
        self.assertEqual(m["anchor"]["amount"], 1234.56)
        self.assertEqual(m["since_anchor"], 22.22)
        self.assertEqual(m["anchor"]["as_of"], "")  # not a clean time, so dropped
        self.assertNotIn("LEAKME", html)
        good["month"]["plan_anchor"]["as_of"] = "2026-01-15T09:45:00-08:00"
        r, html = self.build(self.tool("print(" + repr(json.dumps(good)) + ")"))
        self.assertEqual(page_data(html)["spend"]["month"]["anchor"]["as_of"], "2026-01-15T09:45-08:00")
        bad = json.loads(json.dumps(SPEND))
        bad["month"].update({"plan_anchor": "nope", "plan_view": float("nan")})
        r, html = self.build(self.tool("print(" + repr(json.dumps(bad)) + ")"))
        m = page_data(html)["spend"]["month"]
        self.assertIsNone(m["anchor"])
        self.assertEqual(m["plan_view"], 10.0)  # falls back to the local month-to-date

    def test_nan_or_odd_shapes_from_the_tool_never_break_the_page(self):
        bad = json.loads(json.dumps(SPEND))
        bad["windows"]["today"]["by_model"] = {"a": 1}
        bad["windows"]["week"]["usd"] = float("nan")
        bad["month"]["projected"] = float("inf")
        r, html = self.build(self.tool("print(" + repr(json.dumps(bad)) + ")"))
        data = re.search(r'id="data">(.*?)</script>', html, re.S).group(1)
        self.assertNotRegex(data, r"\bNaN\b|Infinity")
        sp = page_data(html)["spend"]
        self.assertEqual(sp["windows"]["today"]["by_model"], [])
        self.assertEqual(sp["windows"]["week"]["usd"], 0.0)
        self.assertEqual(sp["month"]["projected"], 0.0)

    def test_timeout_and_any_error_leave_the_tab_out(self):
        import importlib.util
        from unittest import mock
        spec = importlib.util.spec_from_file_location("build_mod", BUILD)
        b = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(b)
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"STATUS_SPEND_CMD": sys.executable}), redirect_stderr(err):
            with mock.patch.object(b.subprocess, "run", side_effect=subprocess.TimeoutExpired("claude-spend", 90)):
                self.assertIsNone(b.spend_view())
            with mock.patch.object(b.subprocess, "run", side_effect=TypeError("odd")):
                self.assertIsNone(b.spend_view())
        self.assertEqual(err.getvalue().count("warning: spend section skipped"), 2)

    def test_failing_or_missing_tool_leaves_the_section_out(self):
        for body in ("sys.exit('boom')", "print('not json')", "print('{}')"):
            with self.subTest(body=body):
                r, html = self.build(self.tool(body))
                self.assertNotIn("spend", page_data(html))
                self.assertIn("warning: spend section skipped", r.stderr)
        r, html = self.build("")
        self.assertNotIn("spend", page_data(html))
        self.assertNotIn("spend section skipped", r.stderr)


JIRA = {"generated_at": "2026-01-14T18:00:00Z", "project": "DE", "keys": ["DE-9999"], "summary": "LEAKME title",
        "weekly": {"weeks": ["2026-01-05", "2026-01-12", "not a date"], "created": [3, 4], "closed": [2, "x"]},
        "open_by_status": {"To Do": 5, "Review <b>": 2},
        "sprints": [{"name": "Coverage DE-9999", "start": "2026-01-05", "end": None, "in_sprint": 1, "closed": 3, "active": True, "goal": "LEAKME"}],
        "cycle_h": {"median": 20.5, "p90": 80, "n": 9, "straight_to_done": 2}}


class Jira(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.home = self.dir / "home"
        shutil.copytree(FIX, self.home)
        self.out = self.dir / "out.html"

    def tearDown(self):
        self.tmp.cleanup()

    def build(self):
        r = subprocess.run([sys.executable, str(BUILD), str(self.home / "projects.json"), str(self.out), "--config",
                            str(self.home / "config.json"), "--home", str(self.home), "--now", NOW, "--no-state"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return self.out.read_text()

    def test_jira_feed_is_whitelisted(self):
        (self.home / "feeds" / "jira.json").write_text(json.dumps(JIRA))
        html = self.build()
        j = page_data(html)["jira"]
        for leak in ("LEAKME", "DE-9999", "<b>"):
            self.assertNotIn(leak, html)
        self.assertEqual(j["weeks"], ["2026-01-05", "2026-01-12"])
        self.assertEqual(j["closed"], [2, 0])
        self.assertEqual(j["open_by_status"], {"To Do": 5, "Review b": 2})
        self.assertEqual(j["sprints"][0]["name"], "Coverage")
        self.assertTrue(j["sprints"][0]["active"])
        self.assertEqual(j["cycle_h"]["median"], 20.5)

    def test_malformed_jira_feed_never_stops_the_build(self):
        shapes = ['{"weekly": {"weeks": {"a": 1}}}',
                  '{"weekly": {"weeks": ["2026-01-05"], "created": [1e999]}, "sprints": {"x": 1}}',
                  '{"weekly": {"weeks": ["2026-01-05"]}, "cycle_h": {"median": NaN}, "open_by_status": {"To Do": Infinity}}',
                  '{"weekly": {"weeks": ["2026-01-05"]}, "sprints": [{"name": {"x": 1}, "closed": NaN}], "open_by_status": [1]}']
        for text in shapes:
            with self.subTest(text=text):
                (self.home / "feeds" / "jira.json").write_text(text)
                html = self.build()
                data = re.search(r'id="data">(.*?)</script>', html, re.S).group(1)
                self.assertNotRegex(data, r"\bNaN\b|Infinity")
                j = page_data(html).get("jira")
                if j:
                    self.assertTrue(all(isinstance(x["name"], str) for x in j["sprints"]))
                    self.assertIsNone(j["cycle_h"]["median"])

    def test_stats_tabs_and_hash_targets(self):
        (self.home / "feeds" / "jira.json").write_text(json.dumps(JIRA))
        html = self.build()
        for target in ("'#github-tickets'", "'#github-spend'", "'Stats'", "ticketsTab()", "spendTab()"):
            self.assertIn(target, html)
        self.assertNotIn("spendSection", html)  # spend is a tab now, not part of the home view

    def test_missing_or_bad_jira_feed_leaves_the_tab_out(self):
        self.assertNotIn("jira", page_data(self.build()))
        (self.home / "feeds" / "jira.json").write_text("{not json")
        self.assertNotIn("jira", page_data(self.build()))


if __name__ == "__main__":
    unittest.main()
