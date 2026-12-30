# Board config

### Work board (`board` skill)
<!-- FILL IN: every value the board skill needs. Delete this section if you do not use it. -->
- Board page: <Notion page URL or id; the page holds one inline database>
- Slack user id: <U0XXXXXXX>
- Watched channels: <#project-channel C0XXXXXXX, #alerts-channel C0XXXXXXX (alerts), ...> <!-- tag alert channels with (alerts) so the board also scans them for unhandled alerts -->
- Tracker project: <PROJ>; epics to roll up: <PROJ-100, PROJ-200>
- GitHub org: <org-name>
- Worktree config: ~/bin/.worktree-config.json; scripts: ~/bin/worktree
- Memory dir: <path to the Claude memory directory for this machine>
- Watch-slack state file: ~/.claude/watch-sweep.json <!-- holds the declined list for the board's NUDGE? and PROPOSE questions; the main session writes it -->
- WIP limits (starting values, tune after a week): max_streams 3, max_needs_you 7, carry_flag_days 3
- Product mode: off <!-- experiment; missing means off. on: the session acts as your lead engineer (the board skill's `## Product mode`): it makes routine engineering calls itself, brings you only product calls on one decision card, and writes tickets, PR bodies and Your view product-first; pair it with `/output-style Product` -->
- Projects data source: <collection://... of the Projects database, optional> <!-- one row per workstream; the board appends progress and decisions to its pages -->
- Oncall: <yes|no> <!-- flip at the start of each rotation week; `no` means the board never reads alert channels or tracks alerts -->
- Standup time: <Mon 09:00, Wed 09:00; local time, one entry per standup day; optional> <!-- the first checkpoint less than 90 minutes before it refreshes the standup once; without the line only /board standup refreshes it -->
- Standup style: short <!-- default short: about 4 plain bullets for Yesterday and 4 for Today, related work combined by theme, no ticket keys or PR links, and one Waiting on line that names people and blockers; rollback: detailed (one bullet per topic, up to 8, with Done: lines and a Waiting on review list of PR links); layered: one item per project, at most 4 per label, each a bold line to say aloud plus a folded Context toggle (Project, Why, Affects, Now) filled from the `## Context card` at the top of each project page in the Projects data source, `Context not recorded` when missing, and the session asks you for the gaps; needs the Projects data source line, else short -->
- Access checks: per-machine list in `~/.claude/auth-checks.json`, run by the `daily-auth` skill (start from `skills/daily-auth/auth-checks.example.json`)

#### Standing yeses (`board` skill)
<!-- Optional. Each line is off when missing; `off` keeps the ask. The Always ask list in CLAUDE.md always asks. -->
- Ship-it standing yes: off <!-- on: after a fresh review finds no must-fix and the tests pass, commit, push and open the PR without the ship-it ask; a must-fix, a failing test or a plan marked `Risk: high` still stops and asks -->
- Plan auto-start: off <!-- on: a plan starts without the approval ask when it is 3 PRs or fewer, reversible, inside an already approved project and changes no scope or dates; anything else asks -->
- Decided by default digest: off <!-- on: every choice the session made on its own goes on the day row under "Decided by default" with a one-line reason, most important first (risky or unusual entries on top); the session asks about unseen entries in one grouped question and then marks them seen, with no checkbox to tick; off: the list stays in the plan file only -->

#### Token savers (`board` skill)
<!-- Optional. A missing line means its default. Each line names the value that switches it back. -->
- Gatherer reports: files <!-- default files: gatherers save full reports with ~/bin/board-report and send a short summary; rollback: inline -->
- Gatherer models: tracker opus, slack opus, github sonnet, email sonnet <!-- the default; change a gatherer only after its model trial passes; rollback: set it back here -->
- Model trial: none <!-- default none. Example: tracker sonnet, slack sonnet, email haiku; mornings 3; started YYYY-MM-DD. See "Model trial" below -->
- Tracker gather: delta <!-- default delta: carry unchanged stale-snapshot lines from the last report, re-read only updated tickets (full on Fridays); rollback: full -->
- Tracker close-out check: friday <!-- default friday: read close-out comments only on Fridays, when the Friday check uses them; rollback: daily -->
- Rollover writer passes: 2 <!-- default 2: the goal, rollover edits and standup go into the rollover's one sync writer pass; rollback: 4. Note: 4 restores only the separate goal and edits pass right after the interview. The standup is still built before the sync writer and inserted by it, not by its own edit pass. -->
- Status refresh at rollover: light <!-- default light: full gather on Mondays and after a gap, light on other days; rollback: full -->

Model trial (while the `Model trial` line is set):
- At rollover, each named gatherer also runs on its trial model as a shadow. It saves `<name>-trial` and returns only its `Report:` line. Nothing reads that file except the compare. The tracker shadow always runs in `full` gather mode, so its Stale snapshots are read on their own, not copied.
- After the writer pass, the main session runs `~/bin/board-report compare <main report path> <trial report path>` with the exact `Report:` paths from this run (it refuses files from different days) and appends one dated line per gatherer to `~/.claude/board-reports/trial-log.md`: the date, the gatherer, its `summary` line (with `keys` and `must_keys`) and its `verdict`. A shadow that did not run, a missing file, or `verdict skip` (no must-have keys in the main report, so nothing was tested) is a skip, not a pass. Three skips in a row end that trial as a fail.
- Pass, per gatherer (`compare` prints the verdict): zero `missing ... [must]` lines, checked as (key, section) pairs, in its must-have sections on every trial morning (tracker: Table A, Things that look off, Stale snapshots, Activity since; slack: Waiting on user, Waiting on others, Commitments, Nudges; email: Waiting on user, Waiting on others; a section counts when its name starts with one of these), and at most 2 `missing` keys a morning elsewhere. For email, at least one trial morning must have a human ask in the main report; until one does, the trial runs on, up to 6 mornings, and then fails.
- After the last morning, set `Gatherer models` for each gatherer that passed, remove the trial line, and report one line. A fail keeps the current model and names the missed keys.
