# Board page template

## Database schema

One database, one row per day. Add missing properties with `notion-update-data-source` (add only; never remove `Name`, never trash the data source).

| Property | Type | Purpose |
|---|---|---|
| Name | title | `YYYY-MM-DD (Day)`, e.g. `2026-10-12 (Mon)` |
| Date | date | The day. "Today" is local `date +%F` |
| Status | select: Open / Closed | Open = the live row; Closed at rollover |
| Focus | text | The day's goal in one line (same outcomes as the Today's goal section). The rollover writer sets it to `Goal not set yet (rollover in progress)` until rollover's sync pass writes the confirmed goal |
| Last sync | date with time | When the skill last wrote the page, always UTC with a `Z` suffix |
| Last edited | last_edited_time | Compared with Last sync to detect manual edits before any rewrite |

Counts (needs-you, blocked, carried, done) are not properties. They go in the chat pacing line and the Pacing section.

Default view: sorted by Date descending.

## Day row body ("Your view")

```
## Your TODOs
Manual steps only, in the order to do them; logins from the access check first. The user ticks these; sync keeps ticks and appends.
**Project status page:** <artifact link>
(First line of the section, plain link, not a checkbox. Written only when `~/.claude/project-status/config.json` has an `artifact_url`; rollover carries it to every new row.)
- [ ] `! <login or fix command>` (blocks: <work that waits on it>)
- [ ] <merge / meeting / send / click the user must do by hand>

## Delivered, not confirmed
One line per delivery (a send, a release, a data drop, a report change) the person who asked has not confirmed yet. Sync adds and removes lines; rollover carries them and asks about any past their confirm-by date; the Friday check walks them. Empty when everything delivered is confirmed.
- <what> to <whom>, delivered <YYYY-MM-DD>, confirm by <YYYY-MM-DD, delivered + 5 business days>, confirmation shows as <reply, ticket comment, run, data check>

## Standup
**Yesterday**
- <Theme>: <what got done, one or two short sentences; about 4 bullets>
**Today**
- <Theme>: <what gets done today, goal outcomes first; about 4 bullets>
**Waiting on:** <who for what; then the blockers, or No blockers.>
### Oncall   (only when the previous row has `oncall:` Done-today lines)
- <Theme>: <what was done and why it matters>

# Your view

## Today's goal
Set at rollover, confirmed by the user before the first sync writes it. Three outcomes by default, five at most, each something the user can finish today and checkable.
- [ ] <outcome 1>
- [ ] <outcome 2>
- [ ] <outcome 3>

Changes: none yet. One line per change: <HH:MMZ> <what came in> displaced <what moved out, and where it went>.

## Needs you (decisions, approvals, sends)
- [ ] <TICKET or topic>: <exact ask> (<holder: session or agent name>) <link> (since YYYY-MM-DD)
The `(since ...)` suffix is added at rollover to every carried line; the carry flag reads it.
Order: external people waiting > PR and merge gates > sub-agent approvals > housekeeping.
At most `max_needs_you` lines here; the rest go under Deferred.

## In flight (sub-agents and sessions)
| Work | Stage | Owner | Next step | Link |
|---|---|---|---|---|
Work mentions the project page from the Projects database when one exists.
Stages: planning / plan-review / awaiting-approval / implementing / code-review / pr-open / ci / ready-to-merge / done

## Blocked / waiting on others
| What | Waiting on | Since | Nudge due |
|---|---|---|---|
Example row: `| PR 123 review | reviewer name | 2026-01-05 | 2026-01-08 |`. Nudge due = since + 3 business days. Nudges are drafts, never sent directly.

## Decided by default
- <key>: <what was decided>. Why: <the reason>. <link> (<HH:MMZ>)
Choices the session made without asking (written only with `Decided by default digest: on`), most important first: risky, unusual or easy-to-miss entries (`priority high` events) at the top, routine ones below. Two plain sentences each, for a non-expert. Unseen lines carry to the next day with `(since YYYY-MM-DD)`. Empty when nothing was decided.

## Pacing
- Capacity note: what is reasonable today and what is deliberately deferred.
- Items carried `carry_flag_days`+ days, with a close / defer / delegate proposal for each.
- `Loose ends: N items, oldest D days` with a link to the Loose ends list (only with tidy config). Never copy the list here.

## Deferred
- Items past the WIP limit, kept here so they are not lost.

## Loose ends
- [ ] <item> (added YYYY-MM-DD) <link>   (only without a Projects data source; see the `tidy` skill)

## Done today
- [x] Filled during the day, finalized at rollover.
- Close-out lines go here when a stream finishes: `<key>: Done <n> of <m>. Carried over: <item>, <ticket>, <date>` (or `Carried over: none`).

Scratchpad: <link to the child page>
```

## Projects database (optional)

One row per long-lived workstream, created under the board page when the `Projects data source` config line exists. Property names are what the skill uses; the two tracker columns can be named for your tracker (for example "Jira epic", "Jira tickets").

| Property | Type | Purpose |
|---|---|---|
| Name | title | The workstream, not a ticket |
| Status | select: Active / Waiting / Parked / Done | Active = worked this week; Waiting = blocked on others; Parked = paused on purpose |
| Tracker epic | url | The epic or parent ticket |
| Tracker tickets | text | Child ticket keys, comma separated |
| Owner | text | Person or team |
| Next milestone | date | The next dated deliverable |
| Last update | date | Set by sync when the Progress log changes |
| Public hub | url | Team-facing page, if any |
| Daily rows | relation to the Daily Board, two-way (synced property "Projects") | Every day row that touched the project |
| Summary | text | One line: where we are |

The `tidy` skill's Loose ends list is one Projects row named by the `Loose ends` line of tidy config (`~/.claude/config/tidy.md`), Status Parked, no Priority. Its page body is only a checklist (`- [ ] <item> (added YYYY-MM-DD) <link>`). Standup, the project status page and tidy's stale check skip it.

Page body, identical for every project:

```
## Context card
- What it is: <the bigger project, in plain words>
- Why we are doing it: <the reason>
- Who it affects: <people, teams or systems>
- What we are changing: <the change itself>
- Where it stands: <one line>
- Dates: <deadlines or milestones, or none>
- Say it in one breath: <one sentence a non-expert follows>
Filled from the user's own words. A line nobody has given stays empty; the layered standup then asks for it. The standup-builder's Layered style block names these lines; change both together.
## Where we are
Three to five lines, current as of the last sync, rewritten each time.
## Next steps
- dated where known
## Decisions
| Date | Decision | Why |
|---|---|---|
Append only. The team-facing version goes on the public hub, if any.
## Open questions
- one per line, with who owns it
## Progress log
- YYYY-MM-DD: one dated line per sync that moved the project. Append only.
## Links
- tracker, chat channels and threads, public pages, repos and PRs, local paths
- Slack: each channel, thread and DM that belongs to the project, as links
```

## Child page body ("Claude scratchpad - YYYY-MM-DD")

Fully rewritten on every sync. The user can read it but does not need to. Includes `## Access check (<HH:MMZ>)`: one line per configured check with pass / fixed / needs user / gap, written by the morning access check and carried through the day.

```
# Claude scratchpad

## Sources checked
| Source | When | Agent | Notes |
|---|---|---|---|
Tracker, GitHub, Slack, worktrees, memory, peer sessions (with "as of" when reused).

Row last edited after sync: <the row's Last edited value fetched right after this sync's writes; the next sync compares against it>

## Raw findings
Compact dumps per source: ticket keys, PR numbers, thread timestamps, branch names. Enough to reopen any item without re-running the gatherers.

## Drafts today
| Id | Channel or mailbox | Thread | Gist | Expected | Status |
|---|---|---|---|---|---|
One row per draft the session created today (Slack draft id, email draft id, or "held" for a tracker comment awaiting approval). Expected is `send` or `discard` (superseded drafts). Status starts `pending` and becomes `sent HH:MMZ`, `scheduled`, `discarded` or `not found` when `wrap` verifies it.

## Reactions
Append-only, one line per Slack reaction the session added (review asks picked up or approved): `HH:MMZ <emoji> on <channel> <ts>`. Carried forward on every scratchpad rewrite that day; not a draft, so wrap does not check it.

## Work registry
| Ticket | Repo | Worktree path | Branch | Stage | Plan file | PR | Last agent (name, session) | Updated |
|---|---|---|---|---|---|---|---|---|
Keyed by ticket. Rows persist across syncs and rollovers until stage is done. Survives session restarts; agent names do not, so `resume` reads this row.

## Peer sessions
| Session | Working on | Next step | Waiting on user | Blocked on | As of |
|---|---|---|---|---|---|

## Memory corrections to apply
- <memory file>: <what is wrong> -> <proposed fix>. The session applies it and reports it in one line.

## Decided by default, seen
- <YYYY-MM-DD>: <the entries the session marked seen after asking the user, moved here from the row; kept for the day, then dropped>

## Open questions for the user (not yet asked)
- <project or ticket>: <question> | category: <ask-log category> | options: <a> / <b> | recommended: <x> | source: <agent or sync, HH:MMZ>   (asked in grouped batches of up to four; removed once answered and recorded as a Decision)

## Rollover log
- Rollover started: <UTC timestamp, written first by rollover; the next standup counts activity after it>
- Carried from <previous date>: N needs-you, M in flight, K blocked, J deferred.
- Closed on <previous date>: ...
```

## Standup section rules

The first block of the row after Your TODOs and Delivered, not confirmed, above Today's goal. Built at rollover by the `standup-builder` prompt in `dispatch-prompts.md`, which holds the format rules and the `Standup style` switch (the shape above is the default, short; `detailed` is the older per-topic list with PR links; `layered` groups work by project, each project with a description from its page's Context card and up to 2 pieces of work with ticket and PR links and a folded Context toggle). Refreshed once before the meeting by `standup-refresh` (standup.md). Sync never rewrites it; a full rewrite of Your view copies an existing Standup back verbatim and never writes the placeholder above. `/board done` appends to Done today only.
