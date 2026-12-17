#!/usr/bin/env python3
"""Build a project status page from a data file.

Usage: build.py <projects.json> <out.html> [--config config.json] [--home DIR] [--now ISO] [--no-state]
                [--summary] [--expect-hero TEXT]

  --config    config.json (optional, explicit only).
  --home      folder holding inbox.json, feeds/ and state/ (usually ~/.claude/project-status). Explicit only:
              without it the page shows inbox items from projects.json alone and no state is written.
  --now       fixed clock, for tests.
  --no-state  read state/build.json but do not write it (try-it and test builds).
  --summary   print the hero, the top three Up next rows and the header counts (three lines).
  --expect-hero TEXT
              the hero the caller expects: a case-insensitive part of its title, or its hid; "none" expects
              "Nothing needs you". On a mismatch print the summary, the reason and exit 3 before writing
              the page or the state. Implies --summary.

projects.json:
  as_of        UTC timestamp string
  projects[]   id, name, priority, epic, status (On track | At risk | Blocked | Waiting | Wrapping up),
               progress_pct (0-100), progress_basis, next_milestone, deadline,
               needs_me[] {ask, ticket, due, link, effort ("5m"), who_waits, id, ref, pin, pinned_at}, summary,
               breakdown[] {group, items[] {text, state (done | in progress | waiting | blocked | not started), owner, ref, date}},
               decisions[] {date, decision}, recent_progress[] {date, text},
               links[] {label, url}: tracker links count as the project's tickets (with epic) and Slack channel or
               thread links as its Slack links; label a channel "#name" so the page shows the name,
               next_milestone_date (YYYY-MM-DD, puts the milestone under Running on that day; lead with its position, "chunk 1 of 4"),
               jobs[] {label, done, total, unit, per_day, eta, updated}: long jobs such as a backfill.
               Written by job.py, not by hand; the page works out percent, finish date and lateness.
  waiting_on[] person, what, project_id, since, nudge_due, where, link
  one_offs[]   title (the only required field), state, needs_me (true/false), due, note, ref, progress_pct, pin, pinned_at,
               done_on (YYYY-MM-DD; a done one-off shows under Wins today on that day)
               Small standalone items that belong to no project. Add or finish one with add_oneoff.py.
  shelf[]      {title, added (YYYY-MM-DD), link, done} or a plain string: the loose-ends list, copied by the gather
               step from config shelf.source. Shown with the parked items in the collapsed Shelf and on #shelf.
Every field except a project's id and name is optional; the page skips what is missing.
`link` on a needs_me or waiting_on row (a PR or Slack thread URL) lets the inbox merge it with the feeds.
A bare Slack channel or DM link is not enough: those merge only when titles match too. To tie an ask to an inbox
item on purpose, give both the same `ref` (any string, for example draft:D12), or give the row the inbox item's `id`.
`pin: true` puts an item first in the hero (newest `pinned_at` wins); late counts are unchanged.

config.json (optional, keeps anything specific to one person or company out of the template):
  title        page title
  tracker_url  prefix for ticket keys, for example https://example.atlassian.net/browse/
  github_org   org used to link refs like "repo 123"
  source_note  one sentence shown in the footer
  tz           IANA time zone for "today" (default: this machine's zone)
  inbox        cap, home_count, stale_days, slack_url, effort_defaults and the feed settings (see derive.DEFAULTS)
  feeds        every_minutes, hours, days: the status-feeds schedule, used to tell when a feed is stale
  links        {"patterns": [{"match": "<regex with one group>", "url": "<base>{1}"}]}: link bases for other keys
  stats        settings for ~/bin/eng-stats (it writes feeds/stats.json, shown on the #github page)
  theme        {"light": {"--token": "value"}} overriding the page's color and font tokens (page.css :root).
               The page keeps one look in light and dark; add "dark" only if you want a separate dark palette.
  brand        {"logo": "logo.svg", "logo_dark": "logo-white.svg", "name": "Example Co"}: an optional logo, paths
               relative to the config file's folder. "logo" is drawn in the light theme, "logo_dark" in the dark
               one; a missing variant hides the logo in that theme. SVG, PNG, JPEG or WebP, at most 60 KB each.
               The page shows it at the left of the header.
  shelf        {"source": "<loose-ends page>", "cap": 12, "stale_days": 14}: where the gather step reads loose ends,
               the list's size limit ("N of 12") and the age past which a loose end is flagged.
  motion       "calm", "lively" (default), "bold" or "off": how much the page moves. Only work under way keeps
               moving; prefers-reduced-motion always turns it off. See the Motion block in page.css.
  spend        nothing to set: when `claude-spend` is on PATH (or STATUS_SPEND_CMD names it; set it empty to turn this
               off) the build runs `claude-spend --dashboard-json` and adds a Spend tab to the Stats page (#github-spend).
               Only whitelisted numbers, model names and role keys reach the page. A failure leaves the tab out.

<home>/feeds/jira.json (optional): your own ticket stats for the Tickets tab (#github-tickets), aggregates only:
  generated_at, project, scope, weekly {weeks[], created[], closed[]}, open_by_status {status: n},
  sprints[] {name, start, end, in_sprint, closed, active}, cycle_h {median, p90, n, straight_to_done}.
  Ticket keys, titles and people are never read from it.
  jira         {"site": "...", "project": "ABC", "board": 1}: turns on the rollover's Tickets feed (see SKILL.md Refresh);
               the page itself only reads <home>/feeds/jira.json.
  focus        {"up_next": 3, "cap": 5, "parked_patterns": ["^Idea\\b"], "parked_after_days": 14, "feed_note_hours": 24}:
               the one-screen layout (see derive.DEFAULTS).
"""
import argparse
import base64
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import derive  # noqa: E402


def block(sel, toks, extra=""):
    return sel + "{" + "".join(f"{k}:{v};" for k, v in toks.items()) + extra + "}"


def theme_css(theme):
    css = ""
    if theme.get("light"):
        css += block(":root", theme["light"]) + "\n"
    if theme.get("dark"):
        css += "@media (prefers-color-scheme: dark){" + block(':root:not([data-theme="light"])', theme["dark"], "color-scheme:dark") + "}\n"
        css += block(':root[data-theme="dark"]', theme["dark"], "color-scheme:dark") + "\n"
    return css


LOGO_MAX_BYTES = 60 * 1024
LOGO_TYPES = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def clean_svg(text):
    """An SVG with the obvious scripts, foreign HTML, event handlers and javascript: links taken out.

    This is a light tidy, not a full sanitizer. The real safety comes from how the page shows the logo: only as
    <img src="data:...">, where browsers never run scripts inside the image. Never inline the SVG into the DOM.
    """
    text = re.sub(r"<(script|foreignObject)\b.*?</\1\s*>", "", text, flags=re.S | re.I)
    text = re.sub(r"<(script|foreignObject)\b[^>]*/>", "", text, flags=re.I)
    text = re.sub(r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", text, flags=re.I)
    text = re.sub(r"(href\s*=\s*[\"']?)\s*javascript:[^\"'\s>]*", r"\1#", text, flags=re.I)
    return text


def logo_uri(value, base):
    """A data: URI for one logo file, or None (with a warning) when it is missing, too big or not an image."""
    if not value:
        return None
    path = pathlib.Path(str(value)).expanduser()
    if not path.is_absolute():
        path = base / path
    kind = LOGO_TYPES.get(path.suffix.lower())
    try:
        raw = path.read_bytes() if kind else b""
    except OSError:
        raw = None
    why = ("not an SVG, PNG, JPEG or WebP file" if not kind else "could not be read" if raw is None
           else f"is over {LOGO_MAX_BYTES // 1024} KB" if len(raw) > LOGO_MAX_BYTES else None)
    if why:
        print(f"warning: brand logo {path.name} {why}, skipped", file=sys.stderr)
        return None
    if kind == "image/svg+xml":
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            print(f"warning: brand logo {path.name} is not UTF-8 text, skipped", file=sys.stderr)
            return None
        raw = clean_svg(text).encode()
    return f"data:{kind};base64," + base64.b64encode(raw).decode()


def brand_view(brand, base):
    """The page's brand block: logo data URIs and alt text, or None when no logo loads.

    A missing variant stays missing (no fallback to the other one): a light-background logo on a dark background
    is near invisible, so the page hides the logo in that theme instead.
    """
    if not isinstance(brand, dict):
        return None
    light, dark = logo_uri(brand.get("logo"), base), logo_uri(brand.get("logo_dark"), base)
    if not (light or dark):
        return None
    out = {k: v for k, v in (("logo", light), ("logo_dark", dark)) if v}
    if brand.get("name"):
        out["name"] = str(brand["name"])[:80]
    return out


def read_json(path, label, errors):
    """Parsed JSON, or None when the file is missing. A bad file is noted in errors and skipped."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError) as e:
        msg = f"{path.name} could not be read: {str(e).splitlines()[0][:120]}"
        print(f"warning: {msg}", file=sys.stderr)
        errors[label] = msg
        return None


SPEND_TIMEOUT = 90


def _num(v):
    """A finite number rounded to cents; anything else (text, NaN, infinity, bool) is 0."""
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
        return 0.0
    return round(float(v), 2)


def _list(v, n):
    """The first n items of a list; anything that is not a list is empty."""
    return v[:n] if isinstance(v, list) else []


def _dict(v):
    return v if isinstance(v, dict) else {}


def _iso_time(v):
    """An ISO date-time cut to minutes with its offset ("2026-01-15T09:45-08:00"), or "" for anything else."""
    m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d)(?::\d\d(?:\.\d+)?)?(Z|[+-]\d\d:\d\d)?$", v) if isinstance(v, str) else None
    return m.group(1) + (m.group(2) or "") if m else ""


def _text(v, n):
    """Free text from a feed (a sprint or status name): strings only, ticket-key shapes and markup removed."""
    if not isinstance(v, str):
        return ""
    v = re.sub(r"\b[A-Za-z][A-Za-z0-9]*-\d+\b", "", v)
    return re.sub(r"[^A-Za-z0-9 .()'/,-]", "", v).strip()[:n]


def _model(v):
    v = str(v or "")
    return v if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}", v) else "unknown"


def _role(v):
    return v if isinstance(v, str) and re.fullmatch(r"[a-z]{1,20}", v) else "other"


def spend_clean(d):
    """The Spend block the page may show, copied key by key from claude-spend's dashboard JSON. Anything not
    listed here (and any free text) is dropped, so names, ids and descriptions can never reach the page."""
    if not isinstance(d, dict) or not isinstance(d.get("windows"), dict):
        return None
    labels = {k: _text(v, 30) for k, v in _dict(d.get("role_labels")).items() if _role(k) == k and _text(v, 30)}
    win = {}
    for k in ("today", "week", "month"):
        w = d["windows"].get(k)
        if not isinstance(w, dict):
            return None
        win[k] = {"from": str(w.get("from", ""))[:10], "usd": _num(w.get("usd")), "usd_ex_advisor": _num(w.get("usd_ex_advisor")),
                  "advisor_usd": _num(w.get("advisor_usd")), "agent_runs": int(_num(w.get("agent_runs"))),
                  "by_model": [{"key": _model(x.get("key")), "usd": _num(x.get("usd"))} for x in _list(w.get("by_model"), 12) if isinstance(x, dict)],
                  "by_role": [{"key": _role(x.get("key")), "usd": _num(x.get("usd"))} for x in _list(w.get("by_role"), 12) if isinstance(x, dict)],
                  "avg_run": [{"key": _role(x.get("key")), "runs": int(_num(x.get("runs"))), "usd": _num(x.get("usd"))}
                              for x in _list(w.get("avg_run_usd_by_role"), 12) if isinstance(x, dict)]}
    m = d.get("month") if isinstance(d.get("month"), dict) else {}
    a = m.get("plan_anchor")
    ts = d.get("token_shares") if isinstance(d.get("token_shares"), dict) else {}
    top = []
    for x in _list(d.get("top_runs_today"), 5):
        if isinstance(x, dict):
            hm = re.search(r"started (\d\d:\d\d)$", str(x.get("label", "")))
            top.append({"role": _role(x.get("role")), "model": _model(x.get("model")), "usd": _num(x.get("usd")), "start": hm.group(1) if hm else ""})
    return {
        "today": str(d.get("today", ""))[:10],
        "generated_at": str(d.get("generated_at", ""))[:25],
        "role_labels": labels,
        "windows": win,
        "daily": [{"date": str(x.get("date", ""))[:10], "usd": _num(x.get("usd")), "usd_ex_advisor": _num(x.get("usd_ex_advisor"))}
                  for x in _list(d.get("daily"), 31) if isinstance(x, dict)],
        "shares": {k: _num((ts.get(k) or {}).get("usd_share")) if isinstance(ts.get(k), dict) else 0.0
                   for k in ("cache_read", "cache_write", "input", "output")},
        "top_runs": top,
        "runs_today": int(_num(d.get("agent_runs_today"))),
        "month": {"day": int(_num(m.get("day"))), "days": int(_num(m.get("days_in_month"))),
                  "mtd": _num(m.get("month_to_date_ex_advisor")), "projected": _num(m.get("projected_ex_advisor")),
                  "limit": _num(m.get("limit")) or None,
                  "plan_view": _num(m.get("plan_view")) or _num(m.get("month_to_date_ex_advisor")),
                  "anchor": ({"amount": _num(a.get("amount")), "as_of": _iso_time(a.get("as_of"))}
                             if isinstance(a, dict) else None),
                  "since_anchor": _num(m.get("since_anchor_ex_advisor"))},
    }


def _ints(v, n=24):
    return [int(_num(x)) for x in _list(v, n)]


def jira_clean(d):
    """The Tickets tab, copied key by key from feeds/jira.json. Counts, dates, sprint and status names only."""
    if not isinstance(d, dict) or not isinstance(d.get("weekly"), dict):
        return None
    wk = d["weekly"]
    date = lambda v: v[:10] if isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", v[:10]) else ""
    weeks = [date(x) for x in _list(wk.get("weeks"), 24) if date(x)]
    cy = _dict(d.get("cycle_h"))
    opt = lambda v: _num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
    return {
        "generated_at": str(d.get("generated_at", ""))[:25],
        "project": _text(d.get("project"), 12),
        "weeks": weeks, "created": _ints(wk.get("created")), "closed": _ints(wk.get("closed")),
        "open_by_status": {_text(k, 30): int(_num(v)) for k, v in list(_dict(d.get("open_by_status")).items())[:8] if _text(k, 30)},
        "sprints": [{"name": _text(x.get("name"), 40), "start": date(x.get("start")), "end": date(x.get("end")),
                     "in_sprint": int(_num(x.get("in_sprint"))), "closed": int(_num(x.get("closed"))), "active": x.get("active") is True}
                    for x in _list(d.get("sprints"), 50)[-8:] if isinstance(x, dict)],
        "cycle_h": {"median": opt(cy.get("median")), "p90": opt(cy.get("p90")),
                    "n": int(_num(cy.get("n"))), "straight_to_done": int(_num(cy.get("straight_to_done")))},
    }


def jira_view(home):
    """The Tickets tab from <home>/feeds/jira.json, or None (with a warning) when it is missing or malformed."""
    try:
        return jira_clean(read_json(home / "feeds" / "jira.json", "jira", {}))
    except Exception as e:  # a malformed feed must never stop the build
        print(f"warning: tickets tab skipped: {type(e).__name__}", file=sys.stderr)
        return None


def finite(o):
    """A copy with NaN and infinity replaced by None, so the page's JSON.parse never fails."""
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: finite(v) for k, v in o.items()}
    if isinstance(o, list):
        return [finite(v) for v in o]
    return o


def spend_view(tz=None):
    """Run claude-spend for the Spend section; None (with a warning) when it is missing or fails."""
    cmd = os.environ.get("STATUS_SPEND_CMD")
    cmd = shutil.which("claude-spend") if cmd is None else (shutil.which(cmd) or (cmd if cmd and os.path.exists(cmd) else None))
    if not cmd:
        return None
    args = [cmd, "--dashboard-json"] + (["--tz", str(tz)] if tz else [])
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=SPEND_TIMEOUT)
        if r.returncode != 0:
            raise RuntimeError((r.stderr.strip().splitlines() or ["exit " + str(r.returncode)])[-1][:160])
        out = spend_clean(json.loads(r.stdout))
        if out is None:
            raise ValueError("unexpected JSON shape")
        return out
    except Exception as e:  # bad output from the tool must never stop the build
        print(f"warning: spend section skipped: {str(e).splitlines()[0][:160] if str(e) else type(e).__name__}", file=sys.stderr)
        return None


def page_json(page):
    try:
        text = json.dumps(page, ensure_ascii=False, allow_nan=False)
    except ValueError:
        text = json.dumps(finite(page), ensure_ascii=False, allow_nan=False)
    return text.replace("<", "\\u003c")


def render(page, title):
    html = (HERE / "template.html").read_text()
    for marker, value in (("__TITLE__", title), ("/*__CSS__*/", (HERE / "page.css").read_text()),
                          ("/*__THEME__*/", page.pop("_theme_css")), ("/*__JS__*/", (HERE / "page.js").read_text()),
                          ("__DATA__", page_json(page))):
        html = html.replace(marker, value, 1)
    return html


def summary_lines(view):
    """Three lines a publisher can relay: the hero, the top of Up next and the header chip counts."""
    f = view["focus"]
    h = f.get("hero")
    if h:
        tags = (" [pinned]" if h.get("pin") else "") + (
            f" [{h.get('when')}]" if h.get("late") else " [due today]" if h.get("due") == view["today"] else "")
        where = h.get("project") or ("one-off" if h.get("kind") == "oneoff" else "no project")
        hero = f"hero: {h['title']}{tags} ({where})"
    else:
        hero = "hero: none"
    nxt = " | ".join(f"{n}. {r['title']}" for n, r in enumerate((f.get("up_next") or [])[:3], 1)) or "none"
    counts = (f"counts: {f.get('needs', 0)} need you, ~{f.get('minutes', 0)} min, {f.get('late', 0)} late, "
              f"{len(f.get('running') or [])} running, {len(f.get('wins') or [])} wins today")
    return [hero, f"up next: {nxt}", counts]


def hero_mismatch(f, expected):
    """None when the built hero matches `expected`, else one line saying why it does not."""
    text = expected.strip().lower()
    hero = f.get("hero")
    hit = lambda r: bool(text) and (text in (r.get("title") or "").lower() or text == (r.get("hid") or "").lower())
    if text == "none":
        if hero is None:
            return None
    elif hero is not None and hit(hero):
        return None
    if hero is not None and hero.get("pin"):
        reason = "built hero is pinned"
    elif hero is not None and hero.get("late"):
        reason = f"built hero is late ({hero.get('when')})"
    else:
        reason = ""
    if text != "none":
        rows = ([hero] if hero else []) + list(f.get("up_next") or [])
        rank = next((n for n, r in enumerate(rows, 1) if hit(r)), None)
        if rank is None:
            return "expected item is not open"
        return reason or f"expected item ranks {rank} in need you"
    return reason or f"{f.get('needs', 0)} items need you"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("out")
    ap.add_argument("--config")
    ap.add_argument("--home")
    ap.add_argument("--now")
    ap.add_argument("--no-state", action="store_true")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--expect-hero")
    a = ap.parse_args(argv)

    now = derive.parse_time(a.now) if a.now else datetime.now(timezone.utc)
    if now is None:
        ap.error("--now takes an ISO time")
    d = json.loads(pathlib.Path(a.data).read_text())
    cfg = json.loads(pathlib.Path(a.config).read_text()) if a.config else {}
    theme = cfg.pop("theme", {}) or {}
    d.pop("unsure", None)

    errors, inbox, feeds, prev = {}, None, {"github": None, "slack": None, "stats": None}, {}
    home = pathlib.Path(a.home).expanduser() if a.home else None
    if home:
        inbox = read_json(home / "inbox.json", "session", errors)
        for name in feeds:
            feeds[name] = read_json(home / "feeds" / f"{name}.json", name, errors)
        prev = read_json(home / "state" / "build.json", "state", {}) or {}

    view, state = derive.build_view(d, cfg, inbox, feeds, prev, now, errors)
    if a.summary or a.expect_hero is not None:
        print("\n".join(summary_lines(view)))
    if a.expect_hero is not None:
        why = hero_mismatch(view["focus"], a.expect_hero)
        if why:
            hero = view["focus"]["hero"]
            print(f'hero mismatch: expected "{a.expect_hero}", built "{hero["title"] if hero else "none"}"')
            print(why)
            return 3
    if home and not a.no_state:
        sdir = home / "state"
        sdir.mkdir(parents=True, exist_ok=True)
        tmp = sdir / "build.json.tmp"
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n")
        tmp.replace(sdir / "build.json")

    page = {k: d[k] for k in ("as_of",) if k in d}
    page.setdefault("projects", [])
    page["config"] = {k: cfg[k] for k in ("title", "tracker_url", "github_org", "source_note", "motion") if k in cfg}
    page["config"]["inbox"] = view.pop("inbox_config")
    brand = brand_view(cfg.get("brand"), pathlib.Path(a.config).expanduser().absolute().parent if a.config else pathlib.Path.cwd())
    if brand:
        page["config"]["brand"] = brand
    page.update(view)
    spend = spend_view(cfg.get("tz"))
    if spend:
        page["spend"] = spend
    jira = jira_view(home) if home else None
    if jira:
        page["jira"] = jira
    page["_theme_css"] = theme_css(theme)
    title = str(cfg.get("title", "Project Status")).replace("<", "").replace(">", "").replace("&", "and")
    html = render(page, title)
    pathlib.Path(a.out).write_text(html)
    unlinked = view.get("unlinked") or []
    for u in unlinked[:20]:
        print(f"warning: unlinked mention {u['text']} at {u['where']} ({u['why']})", file=sys.stderr)
    if len(unlinked) > 20:
        print(f"warning: and {len(unlinked) - 20} more unlinked mentions", file=sys.stderr)
    stats_state = next((x["state"] for x in view["sources"] if x["name"] == "stats"), "missing")
    print(f"{a.out}: {len(html)} bytes, {len(page['projects'])} projects, {len(d.get('waiting_on') or [])} waits, "
          f"{view['inbox']['open']} inbox items, stats {stats_state}, {len(unlinked)} unlinked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
