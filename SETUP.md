# Setup on a New Machine

Everything in this repo is generic - nothing references a specific company, repo, or tracker. Commands are fully generic and read machine-specific values from `~/.claude/CLAUDE.md` and `~/.claude/config/`. `FILL IN` markers remain only in `claude-md/`, `config/*.example.md` and `bin/worktree`. This file walks through all of them.

> **Tell your assistant**
> - New machine: "Set up this machine from claude-setup: follow SETUP.md section A."
> - Machine already running an older version: "Upgrade this machine to the latest claude-setup: follow SETUP.md section B; it ends with the setup-audit skill."

## What's in here

| Path | What it is | Installed to |
|---|---|---|
| `commands/pr.md` | `/pr` - commit, create PR, self code review + babysit CI until green | `~/.claude/commands/` (symlink) |
| `commands/babysit-pr.md` | `/babysit-pr` - unblock all open PRs (CI, comments, conflicts) | `~/.claude/commands/` (symlink) |
| `commands/self-review.md` | `/self-review` - subagent review of a plan or implementation | `~/.claude/commands/` (symlink) |
| `commands/start-ticket.md` | `/start-ticket` - fetch ticket, produce implementation plan | `~/.claude/commands/` (symlink) |
| `skills/write-as-zack/` | `write-as-zack` skill - writing-voice rules, with an optional live voice page | `~/.claude/skills/` (symlink) |
| `skills/board/` | `board` skill - daily Notion work board plus sub-agent ticket orchestration | `~/.claude/skills/` (symlink) |
| `skills/reviewing-prs/` | `reviewing-prs` skill - the review rules both `review-pr` and `pr` read first | `~/.claude/skills/` (symlink) |
| `skills/review-pr/` | `review-pr` skill - review a teammate's PR, approve or comment with per-comment approval | `~/.claude/skills/` (symlink) |
| `skills/daily-auth/` | `daily-auth` skill - check and fix every login the day needs, from `~/.claude/auth-checks.json` | `~/.claude/skills/` (symlink) |
| `skills/sync-repos/` | `sync-repos` skill - fast-forward every repo in `~/.claude/sync-repos.json` to its default branch on origin | `~/.claude/skills/` (symlink) |
| `skills/project-status/` | `project-status` skill - a one-screen project status page (one "Do this first" card, up next, running without you, wins today, parked, project rings) built from a data file and published as a private Artifact | `~/.claude/skills/` (symlink) |
| `skills/watch/` | `watch` skill - background waits on PRs, deploys and Dagster runs that wake the session once, plus a cheap 5-minute Slack poll that wakes the session only when you are messaged | `~/.claude/skills/` (symlink) |
| `skills/meeting-capture/` | `meeting-capture` skill - turn one recorded meeting into tracked board items, memory and a short notes file | `~/.claude/skills/` (symlink) |
| `skills/setup-audit/` | `setup-audit` skill - deep audit of the whole setup and the machine's local rules for contradictions, copies and one-offs | `~/.claude/skills/` (symlink) |
| `output-styles/direct.md` | "Direct" output style - answer first, plain english, no hedging | `~/.claude/output-styles/` (symlink) |
| `output-styles/momentum.md` | "Momentum" output style - Direct plus progress tracking and one next action | `~/.claude/output-styles/` (symlink) |
| `output-styles/tldr.md` | "TLDR" output style - 1-3 sentences, expands only on request | `~/.claude/output-styles/` (symlink) |
| `output-styles/eli5.md` | "ELI5" output style - very simple words, the answer first | `~/.claude/output-styles/` (symlink) |
| `output-styles/product.md` | "Product" output style - ELI5 plus lead engineer to product owner, with the decision card | `~/.claude/output-styles/` (symlink) |
| `bin/query_db` | Read-only Postgres query helper | `~/bin/` (symlink) |
| `bin/worktree` | Multi-repo git worktree manager | `~/bin/` (symlink) |
| `bin/wait-for` | Background wait the `watch` skill starts: PR, deploy, Dagster run or Slack poll, one event line then exit (Python 3 standard library; tests in `bin/tests/`) | `~/bin/` (symlink) |
| `bin/pr-precheck` | Lints changed files with autocorrect and runs only their tests, once before the first push; also a read-only `report` and a pre-push `hook` mode (Python 3 standard library; tests in `bin/tests/`) | `~/bin/` (symlink) |
| `bin/status-feeds` | Refreshes the status page's GitHub and Slack inbox data on a schedule, no model in the loop (Python 3 standard library; tests in `bin/tests/`) | `~/bin/` (symlink) |
| `bin/eng-stats` | Caches the org's pull requests and writes `feeds/stats.json` for the status page (aggregates for you and your team, shown on the status page's Stats page) once a day, no model in the loop (Python 3 standard library; tests in `bin/tests/`) | `~/bin/` (symlink) |
| `bin/setup-lint` | Fast no-AI check for rule drift, run by the tests and the weekly tidy; `mark-audited` records a full audit done by hand | `~/bin/` (symlink) |
| `bin/setup-map` | Generates `docs/MAP.md`, the setup map; `--check` says when it is stale, `--local` maps this machine with its local items marked | `~/bin/` (symlink) |
| `docs/MAP.md` | The setup map: which rule wins, a working day, and every item in the repo, generated by `bin/setup-map` (template: `docs/map-template.md`) | not installed |
| `bin/worktree-config.example.json` | Starter config for `worktree` | copy + edit, see below |
| `config/*.example.*` | Per-skill config examples (board, watch, tidy, writing voice, meeting-capture, optional self-review and pr-precheck) | the five skill `.md` files are copied to `~/.claude/config/` when absent, see below |
| `plugins/model-discipline/` | `model-discipline` plugin - the agent-model-guard hook, a SessionStart rules block, and the `playbook` skill | `/plugin install`, see section 4 |
| `plugins/plan-gate/` | `plan-gate` plugin - blocks `ExitPlanMode` until `/self-review` records a pass | `/plugin install`, see section 4 |
| `plugins/new-day/` | `new-day` plugin - nudges every prompt until `daily-auth` has run today | `/plugin install`, see section 4 |
| `claude-md/CLAUDE.md.template` | Generic user-level Claude Code preferences | copied to `~/.claude/CLAUDE.md` if absent |
| `claude-md/MANIFESTO.md` | "The Ten Laws" design-philosophy template to drop into any repo | copy into a repo by hand, fill in the examples |
| `CLAUDE.md` | Rules for changing this repo itself (prompt audits, the hygiene test in `bin/tests/`) | not installed |
| `install.sh` | Does the linking/copying above | - |
| `update.sh` | Pulls, re-runs `install.sh`, and prints what needs per-machine action since your last sync | run after the nudge, see "Updating an existing machine" |

Symlinks mean edits made on any machine land in this repo's working tree - commit and push to back them up.

## A. New machine

1. Prerequisites: section 1.
2. Clone and run `./install.sh`: section 2. It links the commands, skills, output styles and `~/bin` scripts, copies the starter `~/.claude/CLAUDE.md`, and copies the five skill config examples. Then run `./update.sh` once, so the machine records which commit it is on.
3. Fill in every `FILL IN` in `~/.claude/CLAUDE.md` and in the copied config files, and copy any optional config example you want (`self-review`, `pr-precheck`, `claude-spend-prices`): section 3.
4. Install the plugins (`model-discipline`, `plan-gate`, `new-day`) and the optional hooks: section 4.
5. If this machine has its own skills, commands, styles, hooks or rule changes, copy `config/local-rules.example.md` to `~/.claude/config/local-rules.md` and give each one a line (B step 5 says how).
6. Choose an output style with `/output-style <name>`; ELI5 is the plain default. Optional Product mode, where the session acts as your lead engineer and brings you only product calls: add `- Product mode: on` to `~/.claude/config/board.md` and run `/output-style Product`. To turn it off, set `off` and run `/output-style ELI5`. Details: README.md, Product mode.
7. Run `~/bin/setup-lint` and fix or declare what it reports, then `~/bin/setup-map --local` to see this machine's map: which rule wins, what a day runs, and every local item with its layer.
8. Sanity check: section 5. Then restart Claude Code so the rules file, output style and plugins load.

## B. Upgrade a machine already running an older version

Personal values in `~/.claude/CLAUDE.md` and the config files, and this machine's own rules, stay. Nothing here overwrites them.

1. Run `~/Projects/claude-setup/update.sh` (see "Updating an existing machine" below for what it prints). It pulls, relinks through `install.sh` (a regular file in the way that differs from the repo's is moved to `<name>.bak`, or `<name>.bak.<timestamp>` when a `.bak` exists, then replaced), and prints the changelog entries since your last sync, the template sections your `~/.claude/CLAUDE.md` lacks, leftover `.bak` files and plugin drift. Work through the changelog entries it prints, oldest first (from the bottom of the printed list up).
2. Plugins: for each plugin update.sh says has drifted, run the command it prints (marketplace update, uninstall, install), so you end on the version in each `plugins/<name>/.claude-plugin/plugin.json` (`/plugin list` shows what is installed). Install any of the three that is missing: section 4.
3. Bring `~/.claude/CLAUDE.md` up to `claude-md/CLAUDE.md.template` by hand. Copy it aside first. Diff the whole file against the template and copy every new section or changed line, keeping your filled-in values; the changelog entries from step 1 say what changed. A line your file already says in its own words needs no change. The biggest changes, from 2026-12-30:
   - the `## Which rule wins` and `## Keeping these rules clean` sections at the top;
   - the one Always ask list in Communication Style, and the lines that now point to it instead of listing their own asks;
   - the Interview me line: in the main session, batched as the board skill says, and a question that blocks work you are waiting on goes at once;
   - the narrowed "do it directly" line (only for install, run or fix asks) and "no new files" line (handoffs, plan files and asked-for attachments are not covered);
   - the wider Standing default line and the plain English line that yields to a repo's own style rules.
4. Config files in `~/.claude/config/`: `board.md` may get `- Product mode: on|off` (missing means off) and optional `- Standup never name: <keys or PRs>`; a `Standup style` line is now ignored, so delete it when convenient. `watch.md` needs nothing new: the sync-after-approval case of the merge check is built into `wait-for`. Compare each file with its `config/*.example.md` for any other new line.
5. Create `~/.claude/config/local-rules.md` from `config/local-rules.example.md`, or update it if it exists. Give every skill, command, output style, plugin or hook that exists only on this machine, and every repo rule this machine changes, one line: `- <name as installed>: addition|override, <what it does>. Why: <reason>`. Plugins from other marketplaces count as local items too (name them without the `@marketplace` part); `claude plugin list` lists them. Declared items are kept and checked against the core; undeclared ones are flagged.
6. Run `~/bin/setup-lint` and fix or declare everything it reports. A `drift` failure is an edited copy of a repo file: send the change to this repo or restore the link. Then run `~/bin/setup-map --local --out ~/.claude/setup-audit/MAP.local.md`: its "This machine" table also marks plugins and settings hooks as `UNDECLARED`, which setup-lint does not check. Declare those too.
7. Run the `setup-audit` skill once in full. It reviews the core and this machine's local rules together, applies memory upkeep itself, proposes everything else, and records the run so the `Setup audit: due` clock starts. Only when a full audit was instead done by hand, without the skill, record it with `~/bin/setup-lint mark-audited`.
8. Restart Claude Code so the rules file, output style and plugins load.

## 1. Prerequisites

- Claude Code installed and logged in
- `gh` CLI installed and authenticated (`gh auth login`) - needed by `/pr` and `/babysit-pr`
- The built-in `/code-review` skill (ships with Claude Code) - needed by `/pr`'s self review step
- `jq` - needed by `worktree`
- `psql` - needed by `query_db`
- Make sure `~/bin` is on your `PATH`

## 2. Install

```bash
git clone git@github.com:zackcpetersen/claude-setup.git
cd claude-setup
./install.sh
```

On a fresh install (no `~/.claude/CLAUDE.md` yet), `install.sh` also copies `config/board.example.md`, `watch.example.md`, `tidy.example.md`, `writing-voice.example.md` and `meeting-capture.example.md` to `~/.claude/config/<name>.md`. On an existing install it never copies them: it only says which ones are missing, because a missing section can mean you turned that skill off. Copy the ones you want by hand. Skills and scripts read both places; a filled-in value in `~/.claude/config/` wins.

## Updating an existing machine

```bash
~/Projects/claude-setup/update.sh
```

That pulls `origin/main`, re-runs `install.sh`, and prints only what changed since the last time it ran: the commits, the changelog entries below that need a manual step, any template sections added since then that your `~/.claude/CLAUDE.md` lacks, leftover `.bak` files, and whether the installed plugin cache has drifted from the repo. It records the synced commit in `~/.claude/.claude-setup-synced`. The SessionStart nudge hook in section 4 tells you when the clone is behind, so you never have to remember to check.

The manual equivalent, and what `update.sh` does under the hood:

1. Relink. Pick one:
   - `./install.sh` relinks everything: commands, skills, output styles, and
     the `~/bin` scripts. An existing regular file that differs is moved to
     `<name>.bak` (`<name>.bak.<timestamp>` when a `.bak` exists).
     If your `~/bin/query_db` or `~/bin/worktree` are older customized copies,
     this replaces them with the generic versions, so check first.
   - Or link only the commands (mirror the loop for `skills/*/` and
     `output-styles/*.md` if those changed too):

   ```bash
   for f in "$PWD"/commands/*.md; do
     dest="$HOME/.claude/commands/$(basename "$f")"
     if [ -e "$dest" ] && [ ! -L "$dest" ]; then mv "$dest" "$dest.bak"; fi
     ln -sfn "$f" "$dest"
   done
   ```

   Commands that exist only on this machine are not touched either way.
2. Diff `~/.claude/CLAUDE.md` against `claude-md/CLAUDE.md.template`. Copy over every
   section the repo has that yours lacks, and fill in each FILL IN with this
   machine's values. Work through the changelog below for the ones that need
   action.
3. Open section 4 below and compare each remaining snippet (the update
   nudge) against the `hooks` block of `~/.claude/settings.json`. Paste in
   any that are missing or differ. Install any plugins from section 4 that
   `/plugin list` does not show.
4. Confirm: `ls -la ~/.claude/commands/` shows symlinks into the repo, and
   `/pr`, `/babysit-pr`, `/self-review`, `/start-ticket` appear exactly once
   in the slash command list.
5. For each `.bak` (and `.bak.<timestamp>`): `diff <name>.bak <name>`. If the
   backup has anything the repo file lacks, port it into the repo file and
   commit. Only then delete it. A backup is only ever written when a regular
   file that differs from the repo's is replaced,
   so once the link exists no later run will recreate it. Diff before deleting.

### Changelog: changes that need per-machine action

Newest first. Only entries that need a manual step; delete entries older
than 6 months.

- 2026-12-30: Two lines changed in `claude-md/CLAUDE.md.template`.
  The Question gate's check (3) now names its second case (no option
  can be marked Recommended), which the board skill used to state on
  its own; the board now points to the gate. The "What lives where"
  line now names its one exception: the voice skill your
  writing-voice config names may carry its owner's name, and
  `setup-lint` allows it. Per machine: copy the Question gate line and
  the "What lives where" line from the template into
  `~/.claude/CLAUDE.md`.
- 2026-12-30: Nothing runs overnight by default now. Board wrap stops
  every wait, poll, loop and agent the session started, and the next
  day's rollover restarts the Slack poll and PR waits (the watch skill,
  Overnight). Per machine: run ./update.sh. To keep the old behaviour
  (waits other than the Slack poll run overnight), add
  `- Overnight: on` to the `### Watches` section of
  `~/.claude/config/watch.md`; a missing line means off. Same day: the
  merge standing yes now stops to show you anything an approver wrote
  with or after the approval, `/pr` follows the pull request rules in
  your CLAUDE.md before its own, and `install.sh` backs up an edited
  installed file to `<name>.bak.<timestamp>` when a `.bak` already
  exists. No other step needed.

- 2026-12-30: The board's standup has one format, replacing the
  short, detailed and layered styles of the 12-21 and 12-28 entries
  below: grouped by customer or business outcome, up to 2 pieces per
  group with ticket and PR links and a Context toggle, the rest under
  Also. The `Standup style` line in `~/.claude/config/board.md` is now
  ignored, so an old value does no harm; delete it when convenient.
  Optional: add `- Standup never name: <keys or PRs>` there for work
  that must never appear. The merge standing yes also needs every
  review thread answered and no changes requested. Per machine: run
  ./update.sh, then reinstall model-discipline (version 1.2.6, the
  update.sh output has the command) and restart. Optional: copy the
  changed template lines (plain English yields to a repo's own style
  rules for code comments and engineering docs, Interview me is for the
  main session, the standing default covers every reversible question)
  into `~/.claude/CLAUDE.md`.

- 2026-12-30: Product mode, an experiment (review 2027-01-06). The
  session acts as your lead engineer and talks to you as product owner;
  see README, Product mode. New output styles ELI5 and Product. Per
  machine: run ./update.sh. If you had your own
  `~/.claude/output-styles/eli5.md`, it is moved to `eli5.md.bak`;
  diff it against the repo file and port anything missing. To turn it
  on, add `- Product mode: on` to `~/.claude/config/board.md` and run
  `/output-style Product`; to turn it off, set `off` and run
  `/output-style ELI5`.
  Same day: the CLAUDE.md template has a new `## Which rule wins`
  section, one Always ask list in Communication Style (skills now point
  to it), a chat line per Decided by default choice, Done includes
  the tail, a rule that
  drafts show what was checked, and a force-with-lease line. Plans marked
  `Risk: high` (now including anything a customer or partner sees)
  always get the ship-it ask. Per machine: copy the changed lines from
  `claude-md/CLAUDE.md.template` into `~/.claude/CLAUDE.md`.

- 2026-12-28: Replaced by the 2026-12-30 standup entry. The board's standup has a third style, `layered`: one
  item per project, each a bold line to say aloud plus a folded Context
  toggle (the bigger project, why, what it affects, what is next), taken
  from a new `## Context card` at the top of each project page. Missing
  context reads `Context not recorded` and the session asks you for it.
  It needs the `Projects data source` line; without it the standup
  stays short. Existing project pages have no card yet, so the first
  layered days ask about every active project. Per machine, optional:
  add `- Standup style: layered` to `~/.claude/config/board.md`;
  remove it to go back to short.

- 2026-12-21: The model-discipline SessionStart rules block is now
  headed `## Working with sub-agents`, so it no longer shares the
  heading the sub-agent rules appender looks for. Per machine: run
  ./update.sh; reinstall model-discipline (version 1.2.3, the update.sh
  output has the command) and restart. Optional: the CLAUDE.md template
  now gives the 5KB read rule its reason and an exception for reads a
  skill's own steps ask for, and says what an empty CI/CD Policy means;
  copy those lines into `~/.claude/CLAUDE.md` if yours differ.

- 2026-12-21: Replaced by the 2026-12-30 standup entry. The board's standup is shorter by default: about four
  plain bullets for Yesterday and four for Today, related work combined
  by theme, no ticket keys or PR links, and one Waiting on line that
  names people and blockers. Nothing to do per machine. To keep the
  older per-topic list with PR links, add `- Standup style: detailed`
  to `~/.claude/config/board.md`.

- 2026-12-17: Decide by default. The board applies reversible
  recommended choices and lists them under "Decided by default"; new
  `~/bin/ask-log` and `wait-for pr --standing`. Per machine: run
  ./update.sh (it links `ask-log`), add `"Bash(~/bin/ask-log *)"` to
  `permissions.allow` the same way as the `board-event` entry, and to
  turn the standing yeses on copy the `#### Standing yeses` block of
  `config/board.example.md` into `~/.claude/config/board.md` and the
  `Merge standing yes` and `Risk signal` lines of
  `config/watch.example.md` into `~/.claude/config/watch.md`. All are
  off until you set them.

- 2026-12-16: New `meeting-capture` skill. Per machine: rerun `./install.sh`
  to link it, then copy `config/meeting-capture.example.md` to
  `~/.claude/config/meeting-capture.md` and fill it in.

- 2026-12-02: The board's standup is now a short bulleted
  list under Yesterday and Today, with review waits grouped, and it can
  be refreshed once before the meeting with `/board standup`. Per
  machine: optionally add a `Standup time` line to
  `~/.claude/config/board.md` (see `config/board.example.md`) so the
  refresh runs by itself at the first checkpoint in the 90 minutes
  before the meeting.

- 2026-12-02: New `~/bin/board-report`, and the board's
  token savers. Gatherers now save their full reports to
  `~/.claude/board-reports/` and send the main session a short summary;
  rollover writes the goal, edits and standup in one writer pass; the
  status page does a light refresh on ordinary days; gatherer models
  come from config and change only after a shadow trial passes. Every
  change has a config switch back (see the "Token savers" block in
  `config/board.example.md`). Per machine: run ./update.sh (it links the
  new script), add `"Bash(~/bin/board-report *)"` to `permissions.allow`
  the same way as the `board-event` entry, and copy the Token savers
  block into `~/.claude/config/board.md` if you want non-default values.

- 2026-12-21: The advisor model is removed from this setup (Anthropic is
  deprecating it). Per machine: remove `"advisorModel"` from
  `~/.claude/settings.json` if present. update.sh now prints a reminder
  while the key is still there.

- 2026-11-23: Fable was made the advisor model by default (history only,
  now removed, see 2026-12-21 above). Per machine at the time:
  add `"advisorModel": "fable"` to `~/.claude/settings.json`, or run
  `/advisor fable` once.
- 2026-11-23: New `~/bin/board-event`, an append-only event log. The
  board and the status page now update at checkpoints (a sync, the wrap,
  a status ask, or an urgent event) from the log, not on every landed
  fact. Per machine: run ./update.sh (it links the new script), then add
  `"Bash(~/bin/board-event *)"` to `permissions.allow` in
  `~/.claude/settings.json` so sub-agents can append without a prompt.
- 2026-11-23: Board wrap now ends by asking for `/clear` every day, and
  wrap.md has a pickup check for the new session (waits, Slack poll).
  Per machine: run ./update.sh; reinstall model-discipline (version
  1.2.2, the update.sh output has the command) and restart.
- 2026-11-23: The `project-status` page becomes one screen: a "Do this
  first" card, up next, running without you, wins today, a folded
  Shelf (parked items plus loose ends from `shelf[]` in `projects.json`;
  optional `shelf` block in `config.json` with `source`, `cap` and
  `stale_days`; `#parked` still opens it) and one row
  per project by priority, each opening its own page (`#p-<id>`). Every
  header count opens its rows (`#need`, `#late`, `#running`, `#wins`), and
  `#github` holds the PR pipeline, review requests and stats. The nav
  rail and timeline are gone; old page links open the nearest page. Nothing
  breaks: old data and config files build. Per machine: if
  `config.json` sets only `brand.logo_dark`, also set `brand.logo`, or
  the logo stays hidden in the light theme (the header is no longer a
  dark rail). A `theme` that overrides `--rail` (now the hero card) should
  also set `--on-rail` (its headline) and, in `theme.dark`, `--hero` (the
  hero's dark mix). Optional: a `focus` block in `config.json` (`up_next`,
  `cap`, `parked_patterns`, `parked_after_days`, `feed_note_hours`). The
  `eng-stats` schedule stays; its numbers show on `#github`.

- 2026-11-<merge day>: Workflow and self-review changes. Per machine: run
  ./update.sh; reinstall model-discipline (version 1.2.0, the update.sh
  output has the command) and restart; optionally move the ### Work
  board, ### Watches, ### Tidy and ### Writing voice sections from
  ~/.claude/CLAUDE.md into ~/.claude/config/<board|watch|tidy|writing-voice>.md
  (scripts and skills read both places); copy the new template lines
  (Standing default, CI/CD exception, Handoffs size, Issue Tracker,
  External Communications, Review comments, No-ticket repos) into
  ~/.claude/CLAUDE.md; optionally add `Slack poll quiet: ack, bot, fyi`
  so acks, bot posts and FYIs go to a digest instead of waking the
  session (off by default; DMs and direct mentions always wake).
- 2026-11-20: The `project-status` page becomes a dashboard: a new look
  with a left nav rail (a bottom tab bar on phones), KPI tiles, a
  timeline, a PR pipeline, aging bars and new `#projects`, `#prs`,
  `#stats` and `#delivered` pages. Nothing breaks: old data and config
  files build, and old page links still work. Per machine: run
  `./install.sh` (adds `~/bin/eng-stats`). The repo now ships a neutral
  light and dark palette: an old `theme.light` that set a dark
  `--canvas` makes the new header hard to read, so move brand colors to
  the new token names in `theme.light` and `theme.dark` (see
  `skills/project-status/SKILL.md`, Setup step 3). Optional: a `stats`
  block in `config.json` (`team_slug` at least), then
  `eng-stats doctor`, `eng-stats run` (about 25 minutes the first
  time) and the schedule from `eng-stats schedule --print launchd`;
  `links.patterns` for extra link keys.
- 2026-11-19: The `project-status` page gains a home view and an inbox.
  Nothing breaks: an existing `projects.json` and `config.json` build as
  before, and old page links (`#overview`, `#people`, `#oneoffs`,
  `#p-<id>`) still work. Per machine: re-run `./install.sh` to link
  `~/bin/status-feeds`. Optional config keys `tz`, `inbox` and `feeds`
  (see `config.example.json`; defaults apply when missing); set
  `inbox.slack_url` to your workspace archive link base if you use the
  Slack poll. The skill's build command gains `--home
  ~/.claude/project-status` (old commands still work but show no GitHub
  or Slack items). Optional schedule: `status-feeds doctor`, then
  `status-feeds schedule --print launchd` (macOS) or `--print cron`
  (Linux) and install what it prints. The board writes `inbox.json` on
  every sync through `inbox.py`; without the board skill the inbox still
  fills from projects, one-offs, nudges and the feeds.
- 2026-11-19: New `tidy` skill and `~/bin/tidy` (scheduled cleanup at
  board wrap, rollover and a weekly deep clean). Per machine: re-run
  `./install.sh`, add the `### Tidy` block from the template to
  `~/.claude/CLAUDE.md`, then run `/tidy weekly --dry-run` once and read
  the report before any real run.
- 2026-11-17: New `project-status` skill (a visual project status
  page). Per machine: re-run `./install.sh` to link it, then follow
  "`skills/project-status/SKILL.md`" in the fill-in checklist
  (`~/.claude/project-status/config.json`).
- 2026-11-17: The hourly Slack sweep is retired. `~/bin/wait-for slack`
  polls Slack every 5 minutes on the cheapest model (about half a cent
  a poll, around 9 seconds) and wakes the session only when someone
  messaged you. Board sync took over the sweep's other jobs (NUDGE? and
  PROPOSE). Per machine: re-run `./install.sh`; add the new
  `Slack poll` lines from the `### Watches` block of the template to
  `~/.claude/CLAUDE.md` (set `Slack poll: on`, list your user groups);
  delete any hourly sweep cron (`CronList`, `CronDelete`); check it
  with `~/bin/wait-for slack --once` (prints `SLACK ...` or `NOTHING`;
  add `--since 2h` to look further back). Needs the `claude` command on
  the PATH and the Slack MCP plugin signed in.
- 2026-10-31: The `watch` skill dropped its registry. `bin/watch` is
  gone; waits are background `~/bin/wait-for` commands and Slack is
  swept hourly. Per machine: re-run `./install.sh`; `rm ~/bin/watch`;
  archive or delete `~/.claude/watches.json`; trim the `### Watches`
  block to the template (drop Registry, Tick interval, Quiet hours,
  Requests channel and the email connector); repoint the Work board
  `Watch-slack state file` line to `~/.claude/watch-sweep.json`; delete
  any `/watch tick` cron job; in `~/.claude/settings.json` replace
  `Bash(~/bin/watch *)` with `Bash(~/bin/wait-for *)`, keep the Slack
  read tools and `slack_send_message_draft`, and drop the watch-only
  lines `mcp__claude_ai_Gmail__{get_thread,get_message,search_threads,
  create_draft,update_draft}`, `<notion prefix>notion-fetch` and
  `<notion prefix>notion-update-page` unless other skills still use them.
- 2026-10-28: New `watch` skill and `bin/watch` script. Re-run
  `./install.sh` to link `~/bin/watch`; add the `### Watches` block from
  the template; add the allow rules listed in `skills/watch/SKILL.md`;
  reword your watch-slack posting carve-out to name the `watch` skill;
  then retire `~/.claude/commands/watch-slack.md`.
- 2026-10-22: Several changes, each needs a step:
  - Re-run `./install.sh` so the new `daily-auth` and `sync-repos` skills
    get linked into `~/.claude/skills/`.
  - The template gained a `## Handoffs` section (set `Handoff folder:`,
    e.g. `~/handoffs/`, and create the folder) and new rules under
    `## General Preferences`, `## Communication Style` and
    `## Git and Version Control`. Copy them into your CLAUDE.md.
  - The `Access checks` bullets under `### Work board` moved to
    `~/.claude/auth-checks.json`, run by the new `daily-auth` skill. Convert
    your bullets using `skills/daily-auth/auth-checks.example.json`, then
    replace the bullet list with the template's one-line pointer.
  - New `sync-repos` skill: create `~/.claude/sync-repos.json` from
    `skills/sync-repos/sync-repos.example.json`.
  - Run `/plugin marketplace update claude-setup` first, so the
    marketplace knows about the plugin changes below.
  - New `new-day` plugin: `/plugin install new-day@claude-setup`.
  - model-discipline is now 1.1.0 (adds the sub-agent rules appender).
    Run `/plugin uninstall model-discipline@claude-setup` and
    `/plugin install model-discipline@claude-setup`.
  - Restart Claude Code afterwards, since hooks load at session start.
- 2026-10-13: The plan gate is now the `plan-gate` plugin. Remove the
  inline `ExitPlanMode` hook from `~/.claude/settings.json` BEFORE
  installing plan-gate (`/plugin install plan-gate@claude-setup`). Running
  both locks plan mode.
- 2026-09-23: The commit message format left `/pr`. CLAUDE.md's
  `## Git and Version Control` section now has a `Commit message format:`
  line (default `type: description`). Set yours, e.g.
  `[TICKET] type: description`, or `/pr` falls back to the default.
- 2026-09-23: The "do NOT run tests or linters locally" rule left the CLAUDE.md
  template; it is a per-machine time saver for CI setups that re-run
  everything. The `## CI/CD Policy` section is now a FILL IN. Keep the rule
  in your own CLAUDE.md or drop it; nothing else changes.
- 2026-09-22: CLAUDE.md gained `### Issue Tracker` (tracker, MCP plugin,
  ticket URL format, write-confirmation rule). `/pr` and `/start-ticket`
  read it instead of hardcoding values. Add it to your CLAUDE.md.
- 2026-09-22: CLAUDE.md gained `### Writing voice` (optional voice page URL).
  The `write-as-zack` skill reads it instead of holding the URL itself, so the
  skill directory can be symlinked. Add the section if you use a voice page.
- 2026-09-22: `/pr` runs a background self code review (`--review-effort`,
  default medium, opus). Copy the updated `### Finalize PR (/pr)` paragraph
  from `claude-md/CLAUDE.md.template` into yours. Needs the built-in `/code-review`
  skill (ships with Claude Code). No other setup.

## 3. Fill-in checklist

Work through these once per machine:

### `~/.claude/CLAUDE.md`
`install.sh` copies the starter file only if you don't already have one. Open it and fill in every `FILL IN` comment:
- Per-repo notes for the query_db section (which `.env.db.*` files exist, which envs are production)
- The Issue Tracker section (tracker, MCP plugin, ticket URL format)
- Any other machine-specific tools (log search, tracker MCP, etc.)
- The Repo Conventions table (one row per repo: default branch, test command, lint command)
- The `## Handoffs` folder line (e.g. `~/handoffs/`); create the folder with `mkdir -p`

### `skills/daily-auth/SKILL.md`
- No file edits. Copy `skills/daily-auth/auth-checks.example.json` to `~/.claude/auth-checks.json` and list every login and credential this machine needs (cloud SSO, `gh`, SSH keys, VPN, database env files, MCP servers, browser consoles). The skill writes `~/.claude/daily-auth-last-run.json` each day; the `new-day` plugin reads it.

### `skills/sync-repos/SKILL.md`
- No file edits. Copy `skills/sync-repos/sync-repos.example.json` to `~/.claude/sync-repos.json` and list the repo paths to keep current.

### `commands/start-ticket.md`
- Needs your issue tracker's MCP tools available (e.g. install the Atlassian plugin for Jira, or your tracker's equivalent). No file edits required.

### `skills/write-as-zack/SKILL.md`
- No file edits. Copy `config/writing-voice.example.md` to `~/.claude/config/writing-voice.md` (install.sh does this only on a fresh install) and fill it in. The optional voice page URL lives there; delete that bullet to run on the rules written into the skill, which are complete on their own. The rules are Zack's; edit them to describe your own voice.

### `skills/board/SKILL.md`
- No file edits. Copy `config/board.example.md` to `~/.claude/config/board.md` (install.sh does this only on a fresh install) and fill it in. The skill stops with a clear message if it is missing.
- Create one empty Notion page with an inline database (any name, only the default title property) and put its URL on the `Board page` line. The skill adds the columns it needs on first run.
- Optional: add the `Projects data source` line. On the first run the skill creates a "Projects" database under the board page with the schema in `page-template.md` and gives you the `collection://` id to paste back; after that it keeps one page per workstream current.
- Needs the Notion MCP plugin, the Slack MCP plugin, your tracker's MCP plugin, `gh`, and `~/bin/worktree` with its config. The ticket flow also needs `/start-ticket`, `/self-review`, `/pr` and the built-in `/code-review` skill.
- The watch-slack state file path (`~/.claude/watch-sweep.json`); it holds the declined list for the sync's NUDGE? and PROPOSE questions.

### `skills/watch/SKILL.md`
- No file edits. Copy `config/watch.example.md` to `~/.claude/config/watch.md` (install.sh does this only on a fresh install) and fill it in; the skill stops with a clear message if it is missing.
- Slack poll lines: `Slack poll` (on or off), `Slack poll every`, `Slack poll model`, `Slack poll triggers`, `Slack poll user groups` (the Slack tools cannot list your groups, so type them), `Slack poll keywords`, `Slack poll ignore`, `Slack poll quiet` (optional hints that go to a digest instead of waking the session, for example `ack, bot, fyi`; off by default; DMs and direct mentions always wake), `Slack poll state file`, and the optional group DM lines `Slack poll group-dms` (aimed-only or all, default aimed-only), `Slack poll group-dms lookback` (default 60m) and `Slack poll user name`. Check with `~/bin/wait-for slack --once`.
- Add the allow rules listed in the skill's Install section to `~/.claude/settings.json` by hand: `Bash(~/bin/wait-for *)` plus the Slack read tools and `slack_send_message_draft`, so triage and drafts never stop on a permission prompt.
- Needs `gh`, Python 3, and `~/bin/wait-for` (linked by `install.sh`). The Slack poll needs the `claude` command and the Slack MCP plugin; Dagster waits need the `Dagster` config line.

### `skills/project-status/SKILL.md`
- No file edits. Per-machine files live in `~/.claude/project-status/`: `mkdir -p ~/.claude/project-status`, copy `skills/project-status/config.example.json` there as `config.json` and fill in the title, the tracker link prefix, the GitHub org and (optional) your colors under `theme.light`. Brand colors stay in that local file, never in the repo.
- Try it: `python3 ~/.claude/skills/project-status/build.py ~/.claude/skills/project-status/sample-data.json /tmp/project-status.html --config ~/.claude/project-status/config.json --home ~/.claude/skills/project-status/sample-home --no-state --now 2026-01-12T18:00:00Z`, then ask Claude to publish that file as an Artifact.
- Feeds (optional, fills the inbox from GitHub and the Slack poll): set `tz` in `config.json`, run `~/bin/status-feeds doctor`, then `~/bin/status-feeds run --force`, then install the schedule printed by `~/bin/status-feeds schedule --print launchd` (Linux: `--print cron`, add it with `crontab -e`).
- Stats (optional; they fill the PRs tab of the status page's Stats page, reached from the header's "Stats" chip): add a `stats` block to `config.json` with at least `team_slug` (your GitHub team), run `~/bin/eng-stats doctor`, then `~/bin/eng-stats run`, then install the schedule printed by `~/bin/eng-stats schedule --print launchd` (Linux: `--print cron`).
- Then ask Claude for "my project status page". It gathers your projects into `~/.claude/project-status/projects.json`, builds, publishes, and saves the Artifact link in `config.json` so every refresh updates the same page. "Add a one-off: ..." adds a standalone item.
- Needs Python 3 and the Artifact tool. Reads the board's `Projects data source` when you use the `board` skill; without it, tell Claude where your project notes live.

### `skills/tidy/SKILL.md`
- No file edits. Copy `config/tidy.example.md` to `~/.claude/config/tidy.md` (install.sh does this only on a fresh install) and fill it in: the weekly day, any extra repos and report folders, the ages, the Loose ends name, and any `Never touch` paths. Without the section tidy only lists leftovers and changes nothing.
- With a `Projects data source`, create one Projects row with the Loose ends name and Status Parked.
- Check with `~/bin/tidy scan --mode weekly --no-fetch` (read-only; exit 2 means a config problem it names), then `/tidy weekly --dry-run`.
- Needs `git`, `gh`, Python 3 and `~/bin/tidy` (linked by `install.sh`).

### `skills/meeting-capture/SKILL.md`
- No file edits. Copy `config/meeting-capture.example.md` to `~/.claude/config/meeting-capture.md` and fill it in: the meeting recorder's MCP tool prefix, the notes folder, where your planned items live, the private-meeting words, your manager, and who speaks to each external partner. Needs a meeting recorder or transcription MCP server with search and transcript tools, and the `board` skill for tracking.

### `skills/review-pr/SKILL.md`
- No file edits. Needs `gh` and the built-in `/code-review` skill. Uses the writing-voice skill named in `~/.claude/config/writing-voice.md` (copy `config/writing-voice.example.md`) when present, otherwise only the `reviewing-prs` comment rules it pastes into `dispatch-prompt.md`.

### `bin/pr-precheck`
- No script edits. `~/bin/pr-precheck fix` lints changed files with autocorrect and runs only the tests tied to them, once before the first push; `report` prints size, stale generated files and calls inside a lock for the reviewer; `hook` is a check-only pre-push hook (section 4).
- Optional: copy `config/pr-precheck.example.json` to `~/.claude/config/pr-precheck.json` for per-repo overrides (a changed-test command, `"tests": "none"`, skipped languages, generated files).
- Check with `~/bin/pr-precheck report` inside any repo.

### `~/.claude/config/self-review.md`
- Optional. Copy `config/self-review.example.md` and add one `## <repo folder name>` heading per repo with checks `/self-review` applies on top of its generic ones.

### `bin/query_db`
- No script edits needed - it's fully generic: `query_db <env-file> "<sql>"`.
- In each repo you want to query, create gitignored `.env.db.<env>` files at the repo root (e.g. `.env.db.local`, `.env.db.cloud`) with `DATABASE_HOST`, `DATABASE_PORT` (optional, default 5432), `DATABASE_USER`, `DATABASE_PASSWORD`, `DATABASE_NAME`.
- **Verify the repo's `.gitignore` covers them** (`git check-ignore .env.db.local`) before creating them - they are credentials. Never commit them.
- All queries run with `default_transaction_read_only=on`, so writes fail.
- To let Claude Code run it without prompting, add `"Bash(query_db:*)"` (plus the `~/bin/query_db` and absolute-path variants) to the `permissions.allow` list in `~/.claude/settings.json`.

### `bin/worktree`
- Copy `bin/worktree-config.example.json` to `~/bin/.worktree-config.json` (the script looks for its config next to wherever it's invoked from, which is `~/bin` with the symlink layout). Edit it: one entry per repo with `repo_path`, `worktree_base`, `default_branch`, and which untracked files/dirs to copy into each new worktree (`copy_files` / `copy_directories`), plus an optional `dependencies.command` to run after checkout. The config stays in `~/bin`, outside this repo, since it's machine-specific.
- Optional: to use `worktree cleanup`, create a `ticket-status` helper next to the script. The full contract and a copy-paste Jira example live in the `TICKETING INTEGRATION` comment inside `bin/worktree`.

## 4. Claude Code settings to recreate (not stored here)

`~/.claude/settings.json` is deliberately NOT in this repo - it can contain secrets (tokens in its `env` block). Recreate the useful bits by hand:

```json
{
  "permissions": { "defaultMode": "auto" }
}
```

### Advisor model (removed)

The advisor is no longer part of this setup as of 2026-12-21, because Anthropic is deprecating it. If `"advisorModel"` is in `~/.claude/settings.json`, remove that line. update.sh prints a reminder while it is still there.

### model-discipline plugin (the agent-model-guard hook)

The guard is a PreToolUse hook on the `Agent` tool. On a session running an expensive model, it denies subagent dispatches that omit `model` when the agent definition has no `model:` pin - an unpinned dispatch silently inherits the expensive session model. It ships as a plugin, so there is no hook JSON to paste. Full description: [plugins/model-discipline/README.md](plugins/model-discipline/README.md).

Install it from GitHub:

```
/plugin marketplace add zackcpetersen/claude-setup
/plugin install model-discipline@claude-setup
```

Or from your local clone, if you are testing your own edits:

```
/plugin marketplace add ~/Projects/claude-setup
/plugin install model-discipline@claude-setup
```

Restart Claude Code afterwards - hooks load at session start.
The same two steps from a plain shell, for scripts or an agent doing the setup for you:

```bash
claude plugin marketplace add zackcpetersen/claude-setup
claude plugin install model-discipline@claude-setup
```


Notes:

- **Remove any hand-pasted `Agent|Task` entry from `hooks.PreToolUse` in `~/.claude/settings.json`.** Earlier versions of this file told you to wire the guard in by hand. A plugin hook and an identical settings.json hook both fire, so leaving the old entry runs the guard twice.
- `CLAUDE_EXPENSIVE_MODEL_PREFIX` sets which session model the guard polices. Default `claude-fable`; set it to `claude-opus` if opus is your top tier.
- **The session model is a user-settings value; no plugin can set it.** If you want the top model by default, put `"model": "claude-fable-5-2[1m]"` in `~/.claude/settings.json` yourself.
- Both the local-path and GitHub registrations use the marketplace name `claude-setup`, so run `/plugin marketplace remove claude-setup` before switching between them.
- Installed plugins are cached copies under `~/.claude/plugins/cache/`, not live links. After editing the guard, run `/plugin marketplace update claude-setup`, then uninstall and reinstall (`/plugin uninstall model-discipline@claude-setup`, `/plugin install model-discipline@claude-setup`) - `plugin update` and a bare `install` are no-ops while the version in `plugin.json` is unchanged. Or run `claude --plugin-dir ~/Projects/claude-setup/plugins/model-discipline` while you iterate. `update.sh` reports when the cache has drifted.

The plugin also ships two newer hooks: `context-warn` (PostToolUse) tells the main session once when its context passes `CLAUDE_CONTEXT_WARN_AT` tokens (default 400000; `0` or `off` turns it off), and `review-target-guard` denies `/code-review` with a bare PR number.

### Pre-push lint hook (optional)

Add a PreToolUse Bash entry to `~/.claude/settings.json` so every `git push` from Claude is lint-checked (Ruby only by default; `hook_langs` in `~/.claude/config/pr-precheck.json` opts other languages in). It fails open on any error. If you used a hand-made pre-push hook, replace it with this one.

```json
{"matcher":"Bash","hooks":[{"type":"command","command":"~/bin/pr-precheck hook","timeout":120}]}
```

### Update nudge hook (tells you when this repo is behind)

Once a day, on session start, this fetches `origin/main` for the clone at `~/Projects/claude-setup` and prints a one-line nudge into the session context if the clone is behind. It prints nothing when current and fails silently offline. Add it to `hooks.SessionStart` in `~/.claude/settings.json` (adjust the path if you cloned elsewhere):

```json
{
  "matcher": "startup",
  "hooks": [
    {
      "type": "command",
      "command": "d=\"$HOME/Projects/claude-setup\"; [ -d \"$d/.git\" ] || exit 0; f=\"$d/.git/FETCH_HEAD\"; if [ ! -f \"$f\" ] || [ -n \"$(find \"$f\" -mmin +1440 2>/dev/null)\" ]; then git -C \"$d\" fetch -q origin main >/dev/null 2>&1 || exit 0; fi; n=$(git -C \"$d\" rev-list --count HEAD..origin/main 2>/dev/null || echo 0); [ \"$n\" -gt 0 ] && echo \"claude-setup is $n commit(s) behind origin/main. Run $d/update.sh to catch up.\"; exit 0",
      "timeout": 15,
      "statusMessage": "Checking whether claude-setup is behind"
    }
  ]
}
```

### plan-gate plugin (self-review before any plan)

`/self-review` records a marker file under `~/.claude/plan-reviews/` when a plan review completes. The plan-gate hook denies `ExitPlanMode` unless a marker exists for the current project and is under two hours old, then consumes it, so every new plan needs a fresh review. It ships as a plugin, so there is no hook JSON to paste. Full description: [plugins/plan-gate/README.md](plugins/plan-gate/README.md).

```
/plugin install plan-gate@claude-setup
```

Requires `jq`. The marker is keyed on a hash of the project directory, so one review unlocks one plan in one project.

**Remove any hand-pasted `ExitPlanMode` entry from `hooks.PreToolUse` in `~/.claude/settings.json` first.** Earlier versions of this file told you to paste the gate in by hand. If both run, the first one consumes the marker and the second one denies, so plan mode locks.

### new-day plugin (daily login nudge)

Until the `daily-auth` skill has written today's date to `~/.claude/daily-auth-last-run.json`, a UserPromptSubmit hook adds a note to every human prompt telling Claude to run it first. It skips task notifications, loop ticks, scheduled tasks and messages from other sessions. Full description: [plugins/new-day/README.md](plugins/new-day/README.md).

```
/plugin install new-day@claude-setup
```

Requires `jq` (without it the hook stays silent). Needs `~/.claude/auth-checks.json`, see the `daily-auth` checklist in section 3.

And install the plugins you use via `/plugin` (at minimum, your tracker's plugin for `/start-ticket`).

## 5. Sanity check

Open Claude Code anywhere and run `/pr`, `/babysit-pr`, `/self-review`, or `/start-ticket` - they should appear in the slash-command list. `/output-style` should list Direct, ELI5, Momentum, Product, and TLDR. `worktree help` and `query_db` with no args should both print usage.

For the plugins, open a fresh session and check:

- `/plugin list` shows `model-discipline`, `plan-gate` and `new-day` enabled, and the session's context includes the model-discipline rules block.
- On a session running the expensive model, an `Agent` dispatch with no `model` is denied with the guard's message; `model: "sonnet"` goes through.
- `bash plugins/model-discipline/tests/agent-model-guard.test.sh` prints `5/5 passed.`
- `bash plugins/model-discipline/tests/agent-rules-append.test.sh` prints `8/8 passed.`
- `ExitPlanMode` without a review is denied with the plan-gate message; after `/self-review` it goes through once.
- `bash plugins/plan-gate/tests/plan-gate.test.sh` prints `6/6 passed.`
- `bash plugins/new-day/tests/new-day-check.test.sh` prints `9/9 passed.`
- `python3 -m unittest bin/tests/test_status_feeds.py bin/tests/test_eng_stats.py` and `python3 -m unittest discover -s skills/project-status/tests` pass.
- `python3 -m pytest bin/tests/test_tidy.py` passes (or `python3 -m unittest bin/tests/test_tidy.py` without pytest).

If you set this repo up before the plugin existed, delete the leftover `~/bin/agent-model-guard` symlink by hand - `install.sh` no longer creates it, but it also never removes links it has stopped iterating over.

## Keeping the setup clean

This repo is the core rule set; a machine may add declared local rules on top. How it stays cohesive (the write-time rule, `bin/setup-lint`, the `setup-audit` skill, the weekly tidy reminder and the map at `docs/MAP.md`, regenerated with `bin/setup-map`) is in README.md, Keeping the setup clean.
