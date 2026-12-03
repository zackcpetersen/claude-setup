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
  focus        {"up_next": 3, "cap": 5, "parked_patterns": ["^Idea\\b"], "parked_after_days": 14, "feed_note_hours": 24}:
               the one-screen layout (see derive.DEFAULTS).
"""
import argparse
import base64
import json
import pathlib
import re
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


def render(page, title):
    html = (HERE / "template.html").read_text()
    for marker, value in (("__TITLE__", title), ("/*__CSS__*/", (HERE / "page.css").read_text()),
                          ("/*__THEME__*/", page.pop("_theme_css")), ("/*__JS__*/", (HERE / "page.js").read_text()),
                          ("__DATA__", json.dumps(page, ensure_ascii=False).replace("<", "\\u003c"))):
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
