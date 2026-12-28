# Board: standup refresh

Read SKILL.md first; this file holds only the standup refresh.

Rollover builds the standup (sync step 4). Before the meeting it is refreshed once from today's events and the row: no gatherers and no writer pass, one sonnet dispatch.

## When

- `/board standup`: now, whenever the user asks, also after the meeting time. It is not a sync.
- On its own: right after a checkpoint's writer pass (SKILL.md, Event log), once today's rollover is done (goal and Standup on the row), when the board config's `Standup time` line names today's weekday, the time now is in the 90 minutes before that entry, and `~/bin/board-event today` has no `Standup refresh` line inside that window. So at most once a day, and never once the meeting has started. A `/board standup` run before the window does not count, so the automatic one still picks up later events. With no line, or a day it does not name, only `/board standup` refreshes it.
- Never in rollover's sync: the builder has just written it.

## Steps

1. Dispatch `standup-refresh` (sonnet, general-purpose; see Dispatching agents in SKILL.md) with user_name, standup_style, ticket_link_format and never_name (Placeholder sources in SKILL.md), row_url (today's row), github_org (board config) and projects (the rollover writer's return, else `none`). The agent reads today's event log itself; never read or paste it here.
2. Report its one line ("standup refreshed: <what changed>") and nothing else. With `layered` it adds `Context missing: <names>`: queue those as SKILL.md sync step 4 says, and do not report the line.
3. On a BLOCKED or empty reply, run `~/bin/board-event add note board "Standup refresh blocked <YYYY-MM-DD>: <reason>"` (today's date, so it is never dropped as a repeat of an earlier day's note), report it once and do not retry: the event marks the window. The row keeps the rollover standup, or the refresh's last write when the block came after its check failed twice; `/board standup` can still be run by hand.

## Cost

One sonnet dispatch, about 100k tokens: about 54k is the fixed start-up cost of a general-purpose agent, the rest is the two prompt sections (about 12 KB), two row fetches, the second to check the write (about 28 KB each) and today's events in plain text (about 9 KB). Nothing at rollover.

## Common mistakes

| Mistake | Fix |
|---|---|
| Refreshing on every merge or pull request | Append events; one refresh before the meeting |
| Re-running the gatherers for the refresh | The events and the row hold what changed since rollover |
| Sending the refresh through a board-writer pass | The refresh agent writes only the Standup section itself |
