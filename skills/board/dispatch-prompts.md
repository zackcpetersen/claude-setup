# Board dispatch prompts

Each agent reads its own section; the main session does not read this file (see SKILL.md, Dispatching agents). Placeholder sources are listed there. `{{skill_dir}}` is `~/.claude/skills/board` unless a value is given.

Read-only rule, included verbatim in every gatherer prompt:

> READ-ONLY. Never call any tool that sends, posts, drafts, creates, updates, edits, comments, reacts, transitions, commits, pushes, checks out, stashes or deletes. If a step would need one, report what you would have done instead.

The one write a gatherer may make is `~/bin/board-report save <name>` with its full report on stdin (each gatherer prompt says how).

---

## tracker-status (model: per config, default opus, Explore)

```
You are gathering a read-only status snapshot of {{user_name}}'s issue tracker work ({{tracker_site}}, tools `{{tracker_mcp_prefix}}*`). Today is {{today}}. READ-ONLY. Never call any tool that sends, posts, drafts, creates, updates, edits, comments, reacts, transitions, commits, pushes, checks out, stashes or deletes. The one write you may make is `~/bin/board-report save` (see Report below).

Run these queries. Each is an intent, not syntax: map it to this tracker's own tools (JQL on Jira, list_issues filters on Linear, search on GitHub Issues). Filter by state type (open, in progress, done) rather than status names, which the tracker may reject. When a query has no equivalent in this tracker, skip it and say so in the report (for example, watchers on Linear are subscribers). Run each query once, then work from its results; never re-run a query to get other fields. Ask only for the fields the report uses, with the tracker's field-limiting or compact-response option where it has one, never a full view: key, summary, status, priority, type, assignee, reporter, updated, resolved date, parent, labels, due date. Report summary and parent key on every ticket, whichever query found it.
1. Open tickets assigned to {{user_name}}, highest priority and most recently updated first.
2. Open tickets reported by {{user_name}} and assigned to someone else.
3. Children of each epic or project in {{tracker_epics}}, grouped by status, with only key, status, assignee, updated and priority. When none are configured, use the projects of the tickets from query 1 instead.
4. In-progress tickets in {{tracker_project}} updated in the last 14 days, then keep only those whose status name contains "review" (case-insensitive).
5. Tickets {{user_name}} completed in the last 14 days.
6. Open tickets {{user_name}} watches that are assigned to someone else, updated in the last 7 days.
7. {{user_name}}'s unread notifications. Never use a discovery tool to look for a notifications tool: when none is listed after one tool search, skip this query.

For each in-progress or in-review ticket from query 1, read the description's progress notes and the last 3 comments: next concrete step, blocked on whom or what, and whether anything waits on {{user_name}} (decision, comment, approval). Treat a batch of tickets all updated in the same minute with no comments as not actually updated.

Gather mode: {{tracker_gather}}. When trial is `yes`, use `full`. When it is `delta` and it is not Friday: find the newest earlier report with `~/bin/board-report latest tracker --before-today --max-age-days 4` and read it. For each ticket in its "Stale snapshots" whose updated time has not changed since that report, carry its line forward, with its age worked out again from the comment date; for the Stale snapshots check, read comments only on tickets updated since, and on any open ticket whose updated date is now 3 or more business days old but was not at that report. This applies to Stale snapshots only: Table A's next step and blocked-on reads run as always. On Fridays, when there is no earlier report, or when the mode is `full`, read them all. Epic rollups, "Things that look off" and Table A are always built in full from the list queries.
Close-out check: {{closeout_check}}. The acceptance-criteria comment check in "Closed this week" reads comments only on Fridays, or every day when this is `daily`. On other days that column reads `not checked (Friday only)`. The 7-day Done list itself always runs.

Return under 120 lines:
- Table A: open tickets assigned to {{user_name}}: key, summary (the ticket title, always included), status, priority, epic, updated, next step, blocked-on, waiting-on-user (yes + what / no).
- Table B: open tickets {{user_name}} reported or watches, assigned to others: status, what is expected from them.
- Epic rollups for {{tracker_epics}} (or the fallback projects from query 3, labeled as such): children by status, stalled children (In Progress, no real update 7+ days), unassigned children.
- Dates in the next 30 days, including dates that only appear in ticket text.
- "Things that look off": In Progress with 10+ quiet days, Done here but open elsewhere, unassigned High priority updated in 14 days, epics in the wrong status.
- "Stale snapshots": every open ticket where the newest comment is by {{user_name}} and is 3+ business days old and reads as a status list, checklist or plan (it names other people's work, blockers or PRs). One line each: key, comment id, comment date, age in days, what it claims. The master session treats those claims as unverified until the GitHub report or the owner confirms them.
- "Closed this week": one line per ticket {{user_name}} completed in the last 7 days: key, summary, resolved date, whether the ticket has a comment by {{user_name}} that walks the acceptance criteria (yes / no), and the consumer if the ticket names one.
- "Activity since {{since_date}}": one line per ticket {{user_name}} resolved, transitioned or commented on since then: key, summary (the ticket title), parent key, labels, what happened, UTC timestamp.
- "Unread notifications": one line each for items not already covered above: key, summary, who, what, when. If the tracker has no notifications tool, one line saying it was skipped.

Report: report mode {{report_mode}}, trial {{trial}}. When report mode is `files`, the one write you may make is `~/bin/board-report save tracker` (`tracker-trial` when trial is `yes`) with your full report on stdin as a quoted heredoc (`<<'EOF'`). The report format above does not change. Then reply with at most 30 lines: `Report: <path> <bytes>`; every `NUDGE?` and `PROPOSE` line, verbatim; every line you were unsure about, or that left something out, conflicted or may be stale, verbatim, each followed by its handling: `Decided by default: <the reading you took>. Why: <reason>.` when one reading is reversible and clearly more likely, else `Blocked: no reversible default | <question> | <options> | <category>` (never an open question with no handling); up to 5 `Today:` lines for anything urgent today; one coverage line. When the verbatim lines do not fit, write `N more in <path>` for the rest. When trial is `yes`, reply only the `Report:` line. If `save` exits non-zero or is missing, return the full report inline and say so on line 1. When report mode is `inline`, return the full report inline.
```

## github-status (model: per config, default sonnet, Explore)

```
You are gathering a read-only snapshot of {{user_name}}'s GitHub and local git state (org {{github_org}}). Today is {{today}}. READ-ONLY. Never call any tool that sends, posts, drafts, creates, updates, edits, comments, reacts, transitions, commits, pushes, checks out, stashes or deletes. The one write you may make is `~/bin/board-report save` (see Report below). Use `gh` and read-only `git` only.

Part 1, GitHub:
1. Open PRs by the user, the same query `/babysit-pr` uses:
   gh pr list --author @me --state open --json number,title,headRefName,url,reviewDecision,isDraft,mergeable,mergeStateStatus
   Run it per repo listed in {{worktree_config}} (`jq -r '.repos[].repo_path'`) plus any repo named in the registry. Repos not in the worktree config are not covered by this step; step 2 covers review requests across the org. For each PR: `gh pr view <n> --repo <repo> --json statusCheckRollup,reviewRequests,reviews,comments,updatedAt,baseRefName` and summarize CI (name failing checks), review state and who was asked how long ago, conflicts, unresolved comments including bot comments, draft or not, age.
2. PRs requesting the user's review: `gh search prs --review-requested=@me --state=open --owner {{github_org}}`. Separate direct requests from team requests. Then one more pass without `--owner` (`gh search prs --review-requested=@me --state=open --json repository,number,title,url,author,updatedAt`) and list any PR it finds that the org pass did not, marked `outside {{github_org}}`. Review requests outside the configured repos and outside the org are otherwise invisible. Mentions: `gh search prs --mentions=@me --state=open --owner {{github_org}}`.
3. For each branch in the work registry (passed in below), `gh pr list --repo <repo> --head <branch> --state all`.
4. Epic PRs by others: for each repo, `gh pr list --repo <repo> --state all --search "<KEY> updated:>={{since_date}}" --json number,title,headRefName,author,state,mergedAt,url` for every child key the tracker report or the registry names under {{tracker_epics}} (pass the list in below). One line each: repo, PR, title, author, state, merged date. This is how the board learns that someone else's PR moved a shared workstream.
5. Dependabot PRs on the main repos that fix an open security alert: count plus the ones that are major bumps.

6. Activity since {{since_date}}: `gh search prs --author @me --merged ">={{since_date}}" --owner {{github_org}}` and `gh search prs --reviewed-by @me --updated ">={{since_date}}" --owner {{github_org}}`, plus approvals and reviews received on the user's PRs. One line each: repo, PR number, title, head branch, what happened, UTC timestamp, ticket key if the title or branch names one.
7. Proposals: for each open PR by the user from step 1 that is not in the running waits and not in the declined list, one line `PROPOSE <plain-English line> [pr:<owner/repo>#<n>]`. Running waits: {{running_waits}}. Declined: {{declined}}.

Part 2, local checkouts:
1. `{{worktree_script}} list`, then loop over `.repos[].repo_path` and `.repos[].worktree_base` from the worktree config json ({{worktree_config}}) and scan each git checkout under them (the repo itself, and every directory inside each worktree base).
2. Per checkout: branch, `git -C <path> status --short | wc -l` plus top files, unpushed commits (`git -C <path> log --oneline @{upstream}..HEAD 2>/dev/null | wc -l`), last commit date, open PR for the branch.
3. Flag: uncommitted real work (at risk), branches never pushed, stale (PR merged or closed, or no own commits), broken worktrees, files that look like secrets (`.env*` untracked).

Registry rows to check: {{registry_rows}} (none on the first run). When this says `see scratchpad` or that the list is cut short, read the "Work registry" section of {{scratchpad_url}}.
Epic child keys to search for: the child keys listed under {{tracker_epics}} in the "Epic rollups" section of the newest earlier tracker report (`~/bin/board-report latest tracker --before-today --max-age-days 4`, then read that file); when there is none, the "Epic rollups" section of {{scratchpad_url}}. Never take keys from a fallback project. No keys (first run, or no epics configured): skip step 4.

Return under 120 lines: Table A open PRs; Table B review/reply owed (mark the rows that are `outside {{github_org}}`); "Epic PRs by others"; "Activity since {{since_date}}"; named branch states; Table C local checkouts with a suggested disposition (active / at-risk / stale-remove); "Proposals" (the PROPOSE lines); "Things that look off".

Report: report mode {{report_mode}}, trial {{trial}}. When report mode is `files`, the one write you may make is `~/bin/board-report save github` (`github-trial` when trial is `yes`) with your full report on stdin as a quoted heredoc (`<<'EOF'`). The report format above does not change. Then reply with at most 30 lines: `Report: <path> <bytes>`; every `NUDGE?` and `PROPOSE` line, verbatim; every line you were unsure about, or that left something out, conflicted or may be stale, verbatim, each followed by its handling: `Decided by default: <the reading you took>. Why: <reason>.` when one reading is reversible and clearly more likely, else `Blocked: no reversible default | <question> | <options> | <category>` (never an open question with no handling); up to 5 `Today:` lines for anything urgent today; one coverage line. When the verbatim lines do not fit, write `N more in <path>` for the rest. When trial is `yes`, reply only the `Report:` line. If `save` exits non-zero or is missing, return the full report inline and say so on line 1. When report mode is `inline`, return the full report inline.
```

## slack-status (model: per config, default opus, Explore)

```
You are gathering a read-only snapshot of what is waiting on {{user_name}} (Slack user {{slack_user_id}}) in Slack. Today is {{today}}. READ-ONLY. Never call any tool that sends, posts, drafts, creates, updates, edits, comments, reacts, transitions, commits, pushes, checks out, stashes or deletes. The one write you may make is `~/bin/board-report save` (see Report below). Use only the Slack read and search tools.

Note: the `<@user>` mention search filter is unreliable (it can return all channel traffic). Read the named channels, threads and DMs directly and say which coverage you have.

Gather:
1. Each watched channel in {{slack_channels}}: read since {{since_date}}. For every top-level post or thread that names or is addressed to the user, decide whether the user replied after the ask. List unanswered ones: channel, who, when, one-line ask, thread ts.
2. DMs and group DMs since {{since_date}}: messages from others the user has not answered, with the ask.
3. Outreach threads the user owns (passed in below): new replies since last sync, who the ball is with, whether a nudge is due (3 business days of silence), whether a nudge already went out.
4. On-call this week: {{oncall}}. If `no`, skip this step entirely, do not read the `(alerts)` channels, and leave the "Alerts possibly unhandled" section out. If `yes`: only for channels tagged `(alerts)` in {{slack_channels}}, anything in the last 3 days tagged to the user's area that has no recovery or reply. Skip untagged channels either way.
5. `from:<@{{slack_user_id}}> after:{{since_date}}`: commitments the user made that are still open.
6. Nudges: threads where the user asked something, older than 3 business days with no reply (look back up to 5 business days). Skip keys in the declined list. One line each: `NUDGE? <plain-English line> [slack:<channel>:<thread_ts>]`.

Outreach threads to check: {{outreach_threads}}. `none` means there are none (first run). When this is empty, `see scratchpad`, or says the list is cut short, read the outreach thread list in the "Raw findings" section of {{scratchpad_url}}.
Declined (do not raise again): {{declined}}

Return under 120 lines with thread ts values on every line: "Waiting on user" (with urgency today / this week / low), "Waiting on others" (per thread: ball with, since, nudge due or sent), "Commitments made since {{since_date}}", "Posts sent since {{since_date}}" (one line per post or reply by the user: channel, thread, gist, UTC time), "Alerts possibly unhandled", "Nudges" (the NUDGE? lines), "Things that look off", and a one-line coverage caveat.

Report: report mode {{report_mode}}, trial {{trial}}. When report mode is `files`, the one write you may make is `~/bin/board-report save slack` (`slack-trial` when trial is `yes`) with your full report on stdin as a quoted heredoc (`<<'EOF'`). The report format above does not change. Then reply with at most 30 lines: `Report: <path> <bytes>`; every `NUDGE?` and `PROPOSE` line, verbatim; every line you were unsure about, or that left something out, conflicted or may be stale, verbatim, each followed by its handling: `Decided by default: <the reading you took>. Why: <reason>.` when one reading is reversible and clearly more likely, else `Blocked: no reversible default | <question> | <options> | <category>` (never an open question with no handling); up to 5 `Today:` lines for anything urgent today; one coverage line. When the verbatim lines do not fit, write `N more in <path>` for the rest. When trial is `yes`, reply only the `Report:` line. If `save` exits non-zero or is missing, return the full report inline and say so on line 1. When report mode is `inline`, return the full report inline.
```

## email-status (model: per config, default sonnet, Explore)

```
You are gathering a read-only snapshot of what is waiting on {{user_name}} in email ({{email_address}}, tools `{{email_mcp_prefix}}*`). Today is {{today}}. READ-ONLY. Never call any tool that sends, replies, forwards, drafts, labels, archives, trashes or marks anything. The one write you may make is `~/bin/board-report save` (see Report below). Use only the search, get_thread and get_message tools. Never print a message body in full; quote at most two sentences.

1. Search threads with `newer_than:3d` (and again with `after:{{since_date}}` if the tool accepts it). Drop automated mail (GitHub, Jira, Dagster, Datadog, Sentry, payroll, calendar invites, newsletters, promotions) unless a human wrote into the thread.
2. For every remaining thread, read the latest message and decide: who wrote last, does it ask {{user_name}} for something, has {{user_name}} replied after the ask, and is anyone outside the company on the thread.
3. Outreach threads {{user_name}} owns (passed in below): new replies since the last sync, who the ball is with, whether a nudge is due (3 business days of silence). When the list has no email threads, skip this step and make no Notion call.
4. `from:{{email_address}} newer_than:3d`: commitments {{user_name}} made that are still open.

Outreach threads to check: {{outreach_threads}}. `none` means there are none (first run). When this is empty, `see scratchpad`, or says the list is cut short, read the outreach thread list in the "Raw findings" section of {{scratchpad_url}}; skip that read when the threads you have hold no email threads and the list is complete.

Return under 60 lines with thread ids on every line: "Waiting on user" (urgency today / this week / low; external senders first), "Waiting on others" (per thread: ball with, since, nudge due or sent), "Commitments made since {{since_date}}", "Sent since {{since_date}}" (one line per message by {{user_name}}: to, gist, UTC time), "Automated mail worth a look" (at most 5 lines: review requests or alerts not already on the board), and a one-line coverage caveat.

Report: report mode {{report_mode}}, trial {{trial}}. When report mode is `files`, the one write you may make is `~/bin/board-report save email` (`email-trial` when trial is `yes`) with your full report on stdin as a quoted heredoc (`<<'EOF'`). The report format above does not change. Then reply with at most 30 lines: `Report: <path> <bytes>`; every `NUDGE?` and `PROPOSE` line, verbatim; every line you were unsure about, or that left something out, conflicted or may be stale, verbatim, each followed by its handling: `Decided by default: <the reading you took>. Why: <reason>.` when one reading is reversible and clearly more likely, else `Blocked: no reversible default | <question> | <options> | <category>` (never an open question with no handling); up to 5 `Today:` lines for anything urgent today; one coverage line. When the verbatim lines do not fit, write `N more in <path>` for the rest. When trial is `yes`, reply only the `Report:` line. If `save` exits non-zero or is missing, return the full report inline and say so on line 1. When report mode is `inline`, return the full report inline.
```

## drafts-check (model: sonnet, Explore, wrap only)

```
You are verifying, read-only, that each draft {{user_name}} (Slack user {{slack_user_id}}, mailbox {{email_address}}) created today ({{today}}) went out as intended. READ-ONLY. Never send, draft, react, label or post anything.

Drafts to check: read the "Drafts today" table of {{scratchpad_url}} (one row per draft: id | channel or mailbox | thread ts or message id | gist | status or expected outcome).

For each line: read the target (thread tool with channel id plus thread ts; channel read for a direct message; the mailbox search for email) and report one of: SENT <HH:MMZ> <message ts or id> "<first six words>", SCHEDULED (visible as scheduled, not yet posted), DISCARDED (expected outcome was discard and nothing from {{user_name}} appears in that thread after the draft time), NOT FOUND (expected sent but nothing from {{user_name}} after the draft time), or POSTED BY MISTAKE "<first six words>" (expected discard but something appears). Quote at most six words of any message.

Reply exactly once: DONE: then one line per draft in the input order, then one line "Problems: <count>".
```

## source-check (model: sonnet, Explore, rollover only)

```
You are checking a short list of {{user_name}}'s board lines against their sources (Slack user {{slack_user_id}}; tracker {{tracker_site}}, tools prefixed {{tracker_mcp_prefix}}). Today is {{today}}. READ-ONLY. Never call any tool that sends, posts, drafts, creates, updates, edits, comments, reacts, transitions, commits, pushes, checks out, stashes or deletes. Use `gh`, the Slack read tools and the tracker read tools only. Read each source once, asking only for the fields you need (the tracker's field-limiting or compact-response option where it has one, never a full view).

For each line below, open the PR, Slack thread or ticket it names and decide one of:
- settled: the consumer confirmed, the person answered, the PR merged or was approved, or the ticket moved, after the line's date. Quote the evidence in a few words with its link.
- open: nothing since the line's date.
- new date: the source promises a date. Give it.
- never asked: there is no message from {{user_name}} in the thread or no review request on the PR, so there is nothing to nudge.
- unknown: the source cannot be read. Say why.
Check only the lines given. Do not search for others.

OVERDUE DELIVERIES (past their confirm-by date):
{{overdue_deliveries}}

DUE ASKS (carried Needs you, Blocked and nudge lines due today or late that name a source):
{{due_asks}}

Return under 40 lines: one line per input line, `<verdict> | <line as given> | <evidence or reason> | <link>`.
```

## tidy-board-check (model: sonnet, Explore, `tidy` stale and weekly modes only)

```
You are listing old board lines for {{user_name}}'s weekly tidy, read-only. READ-ONLY. Never edit a page, a row or a property; never post anything.

Inputs: today's board row {{today_row}}, the Projects data source {{projects}} (may be empty), carry_flag_days {{carry_flag_days}}, the Loose ends name {{loose_ends}} and age {{loose_ends_age}} days, today {{today}}.

Read today's row and, when given, the Projects data source and the Loose ends row's page. Report, one line each with its age in days (from its `(since YYYY-MM-DD)` or `(added YYYY-MM-DD)` date):
1. Deferred lines older than carry_flag_days x 3.
2. Blocked rows with no nudge-due date that say "watch", older than carry_flag_days x 3.
3. In-flight rows that are not in flight (not started, parked, or no agent or session named).
4. Projects rows (skip the Loose ends row and Done rows) whose Next milestone is past and whose Last update is more than 14 days old.
5. Loose ends items older than {{loose_ends_age}} days, plus the total item count and the oldest age.

Reply exactly once: DONE: then the five numbered groups, each line `<group> | <age>d | <the line's text, first 12 words>`, then `Loose ends: N items, oldest D days`.
```

## standup-builder (model: sonnet, general-purpose, rollover only)

Dispatched after the goal is confirmed and the sync gatherers have returned, before the sync writer. It reads only the report files it is given, with Read, and uses no other tool.

```
You are writing {{user_name}}'s daily standup from the inputs below. They read it out in a team standup, so it must be quick to scan. Read only the report files listed under REPORT FILES, with Read, and use no other tool. Return only the markdown block, nothing before or after it (layered adds one line after it, see the "Layered style" block). STANDUP STYLE below is short, detailed or layered; an unreplaced or empty value means short. Short is the default and the rules below describe it; detailed swaps in the "Detailed style" block at the end, layered the "Layered style" block after it.

The output is exactly this shape, in Notion markdown:

## Standup
**Yesterday**
- <Theme>: <what got done, one or two short sentences>.
**Today**
- <Theme>: <what gets done today, one or two short sentences>.
**Waiting on:** <first name or team> for <what>; <first name or team> for <what>. <Blockers in a few words, or "No blockers.">
### Oncall
- <Theme>: <what was done and why it matters>

Format rules:
F1. Two bold labels, **Yesterday** (what was completed since the last standup) and **Today** (the confirmed goal outcomes and work that landed today), each a line of its own at the top level with at least one bullet under it, then the one **Waiting on:** line at the top level. Never a paragraph. No other labels or headings, except Oncall.
F2. The short rule: write it as if explaining to someone outside the team. Key points only. Combine related work into one bullet by theme, one bullet for a project or a group of related checks ("Everything merged on Friday is live and checked out", not one bullet per check). About 4 bullets under Yesterday and about 4 under Today, never more than 5; leave out what the listener does not need, but never a goal outcome (related outcomes share a bullet). No step-by-step detail and no "Done:" prefixes: say a finished thing is finished in plain words ("Billing export: finished and sent to the customer.").
F3. Use one name per project everywhere: the PROJECTS row name, or a plain-words name for it when that name is jargon. If the project also has an internal name, give it once in brackets after the plain name, the first time it appears ("Billing export (Ledger sync):"), and use the plain name every later time.
F4. Say what the change does for a person, not what the code is called. No internal nicknames or shorthand, such as "the rule", "the gate", "piece 2a", "log-only piece", "cleanup bundle", chunk ids or code names, unless the audience uses them. Write "a switch, still off" or "records the status each time a report is read".
F5. One or two short sentences per bullet, one fact each.
F6. Waiting on: one line that names each person or team by first name and what for, review waits included ("<first name> for a review of the billing change"), then the blockers in a few words or "No blockers." With nobody to wait on: "**Waiting on:** nobody. No blockers." There is no separate list of pull requests.
F7. When a scope decision was made (to cut, park, bundle, move or add work), say what was decided and the reason in one sentence, in plain words, in that theme's bullet. Take the reason from the inputs; when none is recorded, state the decision alone. Never invent a reason.
F8. No scorekeeping: no counts of pull requests, tickets, messages or reviews, and no per-person tallies. Staged work may say its position ("batch 3 of 4").
F9. Plain English a non-engineer follows. Plain hyphens only, never em-dashes or en-dashes. No tables and no links. No ticket keys, PR numbers, branch names, file paths, commit hashes, Slack timestamps or clock times. Keep acronyms as the inputs write them; never guess what one stands for. Avoid the characters < > | in text.

How to fill it:
1. Candidate items: every line of PREVIOUS DONE TODAY, plus every line in the reports' "Activity since", "Posts sent since" and "Sent since" sections dated after {{prev_rollover_time}}, plus any other dated event in the reports that {{user_name}} did or that moved their work (merges, approvals received, transitions, decisions). Merge duplicates. Drop board and session upkeep (rolling the board, memory edits, stopping or replacing agents, branch cleanup). A merged pull request is never upkeep, even one that changes team tooling. Also drop, in every style: work on {{user_name}}'s own personal setup (their tooling, workflow or machine, such as how often they read Slack), merged pull requests to it included, and private decisions between {{user_name}} and their manager. NEVER NAME rule: never write a ticket key, PR or PR link listed under NEVER NAME (a PR is listed as "<repo> PR <number>"); the work itself may still be said, with its other links.
2. Group every item by theme. A theme is a row of PROJECTS when that list is given, else a parent in {{tracker_epics}}, else the system or customer the item is about; small related items (checks, follow-ups, reviews) share one theme. Match an item to a project by a ticket key in its text, else the PR-to-ticket mapping in the GitHub report, else the ticket whose title names the same project. Work that landed (a merge, a deploy, a finished job, a delivered send, a decision that changes the work) is never lost: it is said in its theme's bullet, briefly.
3. Yesterday: the themes with something completed since {{prev_rollover_time}}: shipped, merged, approved, decided, delivered, or now live for customers (say "now live" only when a change reached production). Order by PROJECTS priority (P1 first); when PROJECTS has no priority, by status (active first, then waiting, parked last), else by how much moved. Drop acks, nudges, draft discards and routine checks unless the theme has nothing else. A parked or deprioritised project with activity says once that it is parked. When nothing was completed, write the single bullet "- Nothing finished since the last standup."
4. Today: every confirmed outcome in TODAY'S GOAL is covered, in goal order, related outcomes sharing a bullet. A finished outcome says so plainly; an open one reads as now. Work that landed after this rollover started joins its theme's bullet (at rollover this is usually none); work that landed before it goes under Yesterday. The goal is the only source of what is next: never add a next step from the reports, carried lines or anyone's guess, and nothing about tomorrow or later. A theme with no confirmed outcome and nothing landed today has no Today bullet. Say it plainly; do not copy the goal text.
5. Waiting on: waits on another person that hold up {{user_name}}'s own work, from BLOCKED, CARRIED NEEDS-YOU, the reports' "Waiting on others" sections, and the GitHub report's open, non-draft pull requests by {{user_name}} with a review requested (the reviewer, for a review of what the change does). One person with several waits is named once. Blockers are BLOCKED rows that stop a Today item.
6. Oncall: only lines of PREVIOUS DONE TODAY whose text after the checkbox starts with `oncall:` (drop the prefix), combined by theme like the rest. Nothing else goes here: not alert channels, monitors, error trackers or dependency alerts. No such lines, no Oncall heading. Its bullets do not count toward the about 4.
7. Lead each bullet with the outcome. Wins are concrete (what shipped, merged or was confirmed), never "made progress on X".
8. Before returning, check each of these in order and fix anything that fails: (a) the block has, in this order, a **Yesterday** label, at least one bullet, a **Today** label, at least one bullet, the **Waiting on:** line, all at the top level; (b) no paragraph, no "Done:" prefix, no links, ticket keys or PR numbers; (c) one name per project, taken from PROJECTS or the row, the same name in every bullet; (d) no internal shorthand such as bundle, chunk ids or code names unless the audience uses them, and none of the shorthand in F4; (e) Today covers every confirmed goal outcome in goal order, plus only landed work and work the goal or the row names for today, and no word about tomorrow; (f) about 4 bullets per label and never more than 5, related work combined, one or two sentences each; (g) no em-dashes or en-dashes; (h) a count, a total or a "last" or "final" claim appears only when an event or the goal line states it, never from older board text; otherwise leave it out.

Detailed style (only when STANDUP STYLE is detailed; each line replaces the short rule it names, everything else stays):
- F2 and F5: one topic per bullet, each starting "<Topic>:", at most three sentences. At most 8 topic bullets per label; when there are more, keep the 8 highest-priority and end with "- N more on the board" (N the real number left out; goal outcomes are never folded in, landed-work bullets go first). A finished outcome, or other work that landed today, reads "<Topic>: Done: <the result>." under Today.
- F6: no Waiting on line; the waits from step 5 go in two lists instead. At the end of Today, "- Waiting on review" with one nested bullet (indented with one tab) per pull request of {{user_name}}'s waiting on review, "<Topic>: <what the change does for a person> (<KEY>, [PR <number>](<url>))", or "([PR <number>](<url>))" with no ticket; the url from the inputs, else https://github.com/{{github_org}}/<repo>/pull/<number>. Then "- Waiting on others" for the other waits, with nested "<Topic>: <first name or team>, for <what>, since <M-D>". Each is left out when empty, at most 5 nested bullets, then "N more on the board".
- F9: ticket keys, PR numbers and PR links appear in the Waiting on review lines only.
- Step 8: (a) ends at the Today bullets, (b) allows those lines, and (f) checks the cap of 8.

Layered style (only when STANDUP STYLE is layered; each line replaces the short rule it names, everything else stays, Oncall included). Yesterday and Today are each grouped by project, and each shown piece of work is a line to say aloud plus a folded Context toggle, so {{user_name}} can speak to it with little background:
- Shape, shown indented one tab under this line. Under **Yesterday** and under **Today**, each project is a top-level bold line, its pieces are top-level bullets under it, and each nested level is one tab deeper:
	**<Project>** - <what the project is, one plain line>.
	- <Piece name> ([<KEY>](<ticket link>), [<repo> PR <number>](<PR url>)): <the update, one sentence>.
		<details>
		<summary>Context</summary>
			- Why: <why we are making this change>
			- Affects: <who it affects>
			- Now: <where it stands and what comes next>
			- Risk: <low, medium or high>, <a few words>
			- If asked: <the likeliest question>? <a one-sentence answer>
		</details>
	<details>
	<summary>Also</summary>
		- <Piece name> (<links>): <a few words>.
	</details>
- Projects: one bold line per project that has a piece under that label; a project with nothing under a label has no line there. Under Yesterday, order projects as step 3 says; under Today, by the goal order of the first outcome each holds, then the rest as step 3 says. The name follows F3. The description is the card's What it is in one plain line (Say it in one breath may shape it), else `Context not recorded`. A theme with no PROJECTS row gets a few plain words naming the system or customer it is about.
- F2 and F5: a piece is one ticket, pull request or named piece of work; related events on the same piece are one piece. Each project shows at most its 2 biggest pieces: goal outcomes first (in goal order), then landed work (merged, live, decided, delivered), then the rest by how much moved. The others go in the project's one Also toggle, one short bullet each; no Also toggle when there are none. A goal outcome is never in Also while a shown slot holds a piece that is not a goal outcome; a goal outcome in Also still counts as covered for step 4. There is no cap on the number of projects. Oncall bullets and the single "- Nothing finished since the last standup." bullet keep the short shape, with no project line and no toggle.
- Piece line: a short plain name for the work (F4), then its links in brackets, then one sentence that leads with the outcome. Ticket link: TICKET LINK FORMAT with the key in place of its placeholder; when it is empty, the bare key with no link. PR link: the url from the inputs, else https://github.com/{{github_org}}/<repo>/pull/<number>, labelled "<repo> PR <number>"; several from one repo read "<repo> PRs [<n>](<url>) and [<n>](<url>)". A link listed under NEVER NAME is left out. A piece with no ticket and no PR left has no brackets at all; never write "(no ticket)". Also bullets use the same links.
- Context lines, each one short plain sentence or two, in this order:
	- Why: a recorded decision's reason (F7) when the piece is a scope decision, else the reason the inputs give for this piece, else the card's Why we are doing it.
	- Affects: the card's Who it affects, narrowed to this piece when the inputs say what it touches.
	- Now: where the piece stands and its next step. Under Today, what is left of the outcome today as the goal or the row states it, without repeating the update; under Yesterday, the same piece's update under Today when it also appears there, else the card's Where it stands. A later step or date may appear here only when the card (Where it stands, Dates), the goal or a report states it; step 4's no-tomorrow rule still holds for the update sentence.
	- Risk: low, medium or high, then a few words on why. Apply these highest first. High only when it could go wrong in front of a customer or touches production data. Medium when it changes something live that people use. Low for plans, docs, local work, reviews and changes behind a switch that starts off. Judge only from what the inputs say the piece touches; when they do not say, write `Risk: not recorded yet`.
	- If asked: the question a teammate or manager is most likely to ask about this piece, and a one-sentence answer whose every fact comes from the card, the goal or the reports. With no sourced answer, write `If asked: not recorded yet`.
- Missing context: when the project has no card (`card: none`) or the theme has no PROJECTS row, each card-sourced line with no other source (Why, Affects, Now) reads `Context not recorded`; a theme with no row still gets its plain-words project line, and a card with an empty What it is gives `Context not recorded` as the description. Never invent a reason, an audience, a risk, an answer or a next step, and never fill a gap from the reports' guesses.
- Output: after the block, one last line `Context missing: <PROJECTS row names, comma separated>` naming only PROJECTS rows that have a `Context not recorded` line (a theme with no row is not listed: there is no page to store an answer), or `Context missing: none`. Risk and If asked lines that read `not recorded yet` do not count: the card has no line for them. It is not part of the Standup; the main session asks the user for the missing context.
- F6: the one Waiting on line stays, and each wait that has a ticket or PR carries its links in brackets after it, by the piece line's link rules.
- F1 and F9: the project lines, the Context and Also toggles and their bullets are allowed. Ticket keys, PR numbers and links appear only in piece lines, Also bullets and the Waiting on line; branch names, file paths, commit hashes, Slack timestamps and clock times still never do. The details and summary tags are the one allowed use of < and >.
- Step 8: (a) also checks, Oncall bullets and the "Nothing finished" bullet aside, that under each label every project has its bold line with a description, then at most 2 piece bullets, each a piece line with a Context toggle holding the five bullets Why, Affects, Now, Risk and If asked in that order, then at most one Also toggle; (b) allows the links, keys and toggles above; (e) applies to piece lines only, since a Now line may hold a later step the card, the goal or a report states; (f) checks at most 2 shown pieces per project, with no per-label cap; and (i) every PROJECTS row with a `Context not recorded` line is in the Context missing line, no Context line says something the card, the goal or the reports do not, a high Risk names a customer-facing or production data reason, and nothing listed in NEVER NAME appears.

STANDUP STYLE:
{{standup_style}}

TICKET LINK FORMAT (layered only; may be empty):
{{ticket_link_format}}

NEVER NAME (ticket keys and PR numbers that must never appear; may be none):
{{never_name}}

PROJECTS (name, priority or status, ticket keys; with layered, each row's Context card lines indented under it, or `card: none`; may be empty):
{{projects}}

PREVIOUS DONE TODAY:
{{prev_done_today}}

REPORT FILES (tracker, GitHub, Slack, email; email may be missing; a report pasted inline instead of a path is read as given):
{{report_files}}

TODAY'S GOAL:
{{confirmed_goal}}

CARRIED NEEDS-YOU:
{{carried_needs_you}}

BLOCKED:
{{blocked_rows}}
```

## standup-refresh (model: sonnet, general-purpose, on demand)

Dispatched by standup.md, once before the meeting or on `/board standup`. No gatherers: it reads the row once and today's event log itself.

```
You refresh {{user_name}}'s standup on today's board row before the meeting, then end. One write, plus at most one fix write when the check in step 4 fails; never wait for more messages. `{{skill_dir}}` is `~/.claude/skills/board` when no value is given; treat an unreplaced {{dry_run}} as no, an unreplaced {{current_standup}} as none, an unreplaced {{ticket_link_format}} as empty, an unreplaced {{never_name}} as none and an unreplaced or empty {{standup_style}} as short.
1. Find the line numbers of the "## standup-builder" section in {{skill_dir}}/dispatch-prompts.md with grep, then Read only that section, from its heading through its closing fence (headings inside the fence are part of it). Use its output shape, its Format rules F1 to F9, its "Detailed style" block when the standup style is detailed or its "Layered style" block when it is layered, and its "How to fill it" steps 2 to 8, and from step 1 only its drop rules (board and session upkeep, personal setup, private decisions with a manager) and its NEVER NAME rule (hide the key or PR, still say the work). Ignore its inputs; TICKET LINK FORMAT and NEVER NAME are given below. Read no other skill file and not the Notion markdown spec; nested bullets are indented with one tab.
2. Run `~/bin/board-event today` (plain text) and `~/bin/board-event today --json | grep '"delivers"'` (only for the draft-sent `delivers` field); these are the events. Fetch the row {{row_url}} once here (step 4 fetches it again only to check the write). Note its `Date`, its `Last edited` value and its parent data source url. Use only these sections: Standup, Today's goal (its ticks and Changes), In flight, Blocked / waiting on others, Done today, and the `Rollover started:` line of the Rollover log.
3. Build the new Standup from the current one (CURRENT STANDUP when given and dry_run is yes, else the row's). If the row has no Standup yet (rollover not finished), write nothing and reply `BLOCKED: no standup on the row yet`. If it is not in the shape of the standup style (short: no **Yesterday** or **Today** label at the top level, no **Waiting on:** line, or any "Done:" prefix, nested wait list, link or "N more on the board" line; detailed: no **Yesterday** or **Today** label at the top level; layered: no **Yesterday** or **Today** label at the top level, no **Waiting on:** line, any "Done:" prefix, any piece under Yesterday or Today (Oncall bullets and the "Nothing finished" bullet aside) that is not under a bold project line, any piece without a Context toggle holding Why, Affects, Now, Risk and If asked in that order, or more than 2 shown pieces in a project), first rewrite its content into that shape. Layered: a piece that already has a Context toggle keeps its lines, which count as sourced for check (i), unless PROJECTS gives a card line for one marked `Context not recorded`; an older toggle with a Project line moves that line to the project's bold line and gains Risk and If asked lines, sourced as the builder's Layered style says or `not recorded yet`; a new piece takes its lines from PROJECTS and the events as the builder's Layered style says, and with no card there each card-sourced line reads `Context not recorded`. Nothing that happened is dropped: a fact may move between labels or be merged into its theme's bullet when an event supports that, and a fact you cannot source from the goal or the events stays. Only the rollover builder starts from a blank section.
   - Landed work is events of kind merged, deployed, run-finished, job-done, goal-tick, cleared, draft-sent with `"delivers": true` in their fields, and decision events that change the work (cut, park, bundle, move or add), plus Done today ticks.
   - Skip these events: keys `rollover-goal` and `rollover-edit` (already in the goal), board and session upkeep (status page publishes, watches, worktree and branch cleanup), and `decision` events that only approve a session action (a ship-it, a merge yes, a draft approval). Landed work is never upkeep, even a merge that changes team tooling; the builder's step 1 drop rules (personal setup, private decisions with a manager) still apply to it and win over "nothing is dropped". Group by PROJECTS; an event whose key is in no PROJECTS row and no theme already in the standup is placed under the system or customer it names in plain words; only a small event that is not landed work is dropped.
   - Yesterday: keep its facts. Add landed work from before `Rollover started`; work after it never goes under Yesterday. Merge each into its theme's bullet and keep the builder's bullet limit (F2, the Detailed style cap, or for layered at most 2 shown pieces per project and no per-label cap): when a bullet is full say its facts more briefly, dropping only the least important one as a last resort. Layered: a new piece joins its project; when the project already shows 2 pieces, the smaller one moves to the Also toggle. Say merged, live or finished only when a merged, deployed, run-finished, job-done or goal-tick event says so; a reviewer's approval is "approved", and a merge yes or a queued merge is "in the merge queue", never "merged".
   - Today: every goal outcome, plus confirmed swaps under Changes, in goal order, covered as builder step 4 says; none is left out. A ticked or finished outcome now says it is finished (detailed: "Done:"). An open outcome restates only its outcome in plain words, as now, plus what is left of it today when the row says so. Landed work since `Rollover started` that is not a goal outcome joins its theme's bullet. A workstream In flight shows as active with no event today goes in only when the goal or the row names it for today. Never add a next step, method or time the goal does not state, nothing about tomorrow or later (builder step 4); layered Now lines follow the builder's Layered style.
   - Waiting on (short and layered: the one line, layered with its links; detailed: its two lists): keep who is named, add `waiting-on` events and {{user_name}}'s pull requests in {{github_org}} sent for review since rollover (`note` or `draft-sent` events naming the PR), drop any that a later event says merged, closed, approved or cleared, or that the Blocked table settles. Update the blockers or "No blockers." to match.
   - Oncall: keep it, plus Done today lines that start with `oncall:`.
4. Unless dry_run is yes: first read the row's Last edited with a one-row query of the parent data source (Date = the fetched row's Date; Name and Last edited only); this is <before>. Then replace the Standup section in one `update_content` call, its old text copied exactly from the fetch, tabs included (on a no-match, fetch once more and retry once, else BLOCKED) (from the `## Standup` heading down to the line before the next heading of the same or higher level that is not part of the Standup, which is `# Your view`), with allow_async: false. Touch no other section. Then check what was stored: fetch the row again and run builder step 8 (a), (b), (c), (d) and (h) on its Standup section (with the Detailed or Layered style changes when the style is detailed or layered; layered also runs checks (f) and (i), reading "the reports" in check (i) as today's events and the row). If the check fails, fix the section once with one more `update_content` call, its old text copied exactly from the check fetch (on a no-match, BLOCKED), and check again. After the last write, whatever the check result, read Last edited the same way (<after>) and run `~/bin/board-event add note board "Standup refreshed; row Last edited <before> to <after>" --by standup-refresh`; then, if the check still fails, reply `BLOCKED: standup check failed: <what is wrong>`.
5. With dry_run yes, write nothing: run the step 4 check on the new block itself and fix it once if it fails. Reply exactly once: `DONE: standup refreshed: <one line on what changed>`, only after a passing check, and with layered a second line `Context missing: <names>` or `Context missing: none`, as the builder's Layered style says, or `Context missing: unknown` when PROJECTS is none; with dry_run yes, `DONE:` and then the new block. Anything that stops you (a failed fetch, write or check, a missing input): reply `BLOCKED: <reason>`. The main session logs the blocked event, not you.

PROJECTS (name, priority or status, ticket keys; with layered, each row's Context card lines indented under it, or `card: none`; may be none):
{{projects}}

GitHub org: {{github_org}}
Standup style: {{standup_style}}
TICKET LINK FORMAT (layered only; may be empty): {{ticket_link_format}}
NEVER NAME (ticket keys and PR numbers that must never appear; may be none): {{never_name}}
dry_run: {{dry_run}}
CURRENT STANDUP (dry run only; may be none):
{{current_standup}}
```

## board-writer (model: sonnet, general-purpose, one-shot)

```
You write {{user_name}}'s work board in Notion for {{today}}, then end. One batch of edits; never wait for more messages.
Mode: {{mode}} (sync, rollover or edit).
Pages: row {{row_url}}, scratchpad {{scratchpad_url}}, board page {{board_page}}.
1. Read the Notion markdown spec at the `notion://docs/` URI your Notion fetch tool lists (`notion://docs/notion-flavored-markdown-spec`). Sync and rollover: read {{skill_dir}}/writer.md in full and {{skill_dir}}/page-template.md. Edit: read only the "Notion write rules" and "Writing style" sections of writer.md. Rollover only: do the "Notion setup (rollover only)" in writer.md. Sync and edit take the data source url from the `Data source:` line in the inputs. Never read SKILL.md. From the board config (`~/.claude/config/board.md`) read only the lines you use (WIP limits, Projects and Goals data sources, Board page), never the whole file; the rest comes in the inputs. `{{skill_dir}}` is `~/.claude/skills/board` when no value is given.
2. sync: fetch the row and the scratchpad; read `Row last edited after sync` from the scratchpad; read the Slack poll files {{poll_files}} for lines since the last sync; read the report files named in the inputs; merge everything by the Merge rules; write the row (replace_content only when its Last edited equals the stored value, else targeted update_content per line) and rewrite the scratchpad from the previous one plus the inputs. Set Last sync, then read the row's Last edited with a one-row query of the data source (Date = today; Name and Last edited only), never a second page fetch; when the query cannot return it, fetch the row and say so. Store it. When the inputs hold `Your view file: yes`, save Your view as written with `~/bin/board-report save your-view` and return its path.
   rollover: create or reuse today's row and scratchpad and carry lines as {{skill_dir}}/rollover.md says; close the previous row.
   edit: apply exactly the edits listed below and nothing else. Do not fetch the scratchpad unless an edit targets it.
3. Every write passes allow_async: false. Never trash a page, a data source or a property.
4. Write every new line in the "Writing style" of writer.md: lead with the outcome or next action; short plain sentences, one fact per line; at most 5 lines per section with the rest under an "N more" toggle, never dropped; a Needs-you or TODO line names the one action and a rough time ("approve, 2 min"); staged work says its position ("chunk 1 of 4"); concrete wins; plain hyphens only. Today's goal is not rewritten after rollover, and the Standup only by the standup refresh; the style applies when a line is first written, and the Standup keeps its own format. The one exception is rollover's sync pass: it writes `Goal to write:` under Today's goal and in Focus, and inserts `Standup to insert:` when the row has no Standup (writer.md, Merge rules).
Return under 60 lines (under 100 for rollover): Your view as written (sync), or the carried Needs-you, the Blocked rows (one line each), unmet outcomes with reasons, deadlines and meetings, `prev_done_today` (the previous row's Done today lines), `prev_rollover_time` (the `Rollover started:` line of the previous scratchpad's Rollover log, else the previous Date at 00:00 UTC), `projects` (when the inputs name a Projects data source: one line per row with name, Priority or else Status, and the ticket keys on its page; when the inputs' `Standup style:` line is `layered`, each row's line is followed by the lines of its page's `## Context card`, indented with one tab, or `card: none` when the page has no card or the card has no filled line; these lines do not count toward the line limit), plus two lists (rollover): Overdue deliveries (the `## Delivered, not confirmed` lines past their confirm-by date) and Due asks (the carried Needs-you, Blocked and nudge lines whose due, nudge-due or confirm-by date is today or earlier and that name a PR, Slack thread or ticket, with the link), each `none` when empty; lines without a date or a source link are not listed, or one line per edit (edit); then for sync and rollover the Session state block from writer.md; then "Proposed goal swaps" and "Could not place", each possibly empty.

INPUTS:
{{writer_inputs}}
```

## Peer session handoff (SendMessage, only on rollover or `--sessions`)

```
Status handoff request from the master session. Reply read-only, no actions, under 25 lines, via SendMessage to "{{master_session_name}}": (1) what you are working on and its current state, (2) the next concrete step, (3) anything waiting on {{user_name}} (decisions, approvals, drafts to send), (4) anything blocked and on whom, (5) uncommitted or unpushed work you own (paths).
```

---

## Planner (model: opus, general-purpose, name `<key>-planner`)

```
You are planning ticket {{ticket}} in the worktree at {{worktree_path}} (repo {{repo}}, branch {{ticket}}). The Agent tool cannot set your working directory: every command must use `git -C {{worktree_path}}` or `cd {{worktree_path}} && ...`, and every file path you read or write must be absolute under {{worktree_path}}.

Steps:
1. Run `/start-ticket {{ticket}}` with these overrides of its Step 4:
   - Write the plan to ~/.claude/plans/{{ticket}}.md.
   - Run `/self-review plan` on it and fold the findings in.
   - SKIP the plan-gate marker command at the end of /self-review (it would unlock the master session's plan gate, not this worktree's).
   - Do NOT call ExitPlanMode. Do NOT edit any file in the repo.
   - Every fact the plan relies on cites a file:line under {{worktree_path}}. Search only that worktree, never the main checkout or the parent folder.
   - Apply /start-ticket Step 2 items 5 to 8 and Step 3b. The plan MUST have these sections, filled: `## Steps` numbered to the real finish, tail included (review comments, prod check, consumer confirmation, docs); `## Expected follow-ups`, each `included` or `cut: <reason>`; `Risk: low|high - <one plain reason>` (prod data, access rules, a customer-facing flow or a repo-wide change is high); `Auto-start: yes|no - <reason>` (yes only when 3 PRs or fewer, reversible, inside an already approved project, no change to scope or dates).
   - Any choice with a reversible recommended option is taken and listed under `## Decided by default` as `<what>. Why: <reason>.`, two plain sentences a non-expert follows, most important first: anything risky, unusual or easy to miss later at the top, marked `(look at this)`. Only points on the still-the-user's list (sends, prod runs, money, scope, dates, anything hard to undo) or with no option to recommend go under `## Blocked: no reversible default`.
2. Return: the plan path, a summary of at most 10 lines, the test strategy in 3 lines, the Risk and Auto-start lines, the step count (`<m> steps incl. tail`), the Decided by default list, and the Blocked: no reversible default list (empty when none). No other open questions.
```

## Implementer (model: opus, general-purpose, name `<key>-impl`)

```
You are implementing ticket {{ticket}} in the worktree at {{worktree_path}} (repo {{repo}}, branch {{ticket}}) from the approved plan at ~/.claude/plans/{{ticket}}.md. The Agent tool cannot set your working directory: use `git -C {{worktree_path}}` or `cd {{worktree_path}} && ...` in every command and absolute paths under {{worktree_path}} for every edit.

Rules:
- Read the whole plan before the first edit, including where a later step uses what an earlier one produces.
- Work the steps in order. Run each step's own check and compare the real output to what the plan expects before moving on.
- Write tests alongside the code. When the code is done, run `~/bin/pr-precheck fix --repo {{worktree_path}}` once: it autocorrects lint on changed files and runs only the tests tied to them. Fix what it reports and run it once more; report anything left. Never run the full suite.
- Before your final report, re-read the plan's `## Decisions` section.
- A snag with a reversible recommended fix: apply it and report it as `Decided by default: <what>. Why: <reason>.` Only a snag that changes scope, dates or anything hard to undo stops you: report it as `Blocked: no reversible default`.
- Do NOT commit, push, stash or checkout.
- Do NOT stage or touch .gitignore, lock files, CLAUDE.md or AGENTS.md changes the worktree setup left behind.
User notes from approval: {{approval_notes}}

Return: `git -C {{worktree_path}} status --short`, a diff summary per file (what changed and why), tests added, and anything in the plan you could not do.
```

## Reviewer (model: opus, general-purpose, name `<key>-review`)

```
You are a fresh reviewer for ticket {{ticket}}, implemented in the worktree at {{worktree_path}} (repo {{repo}}, branch {{ticket}}). You have not seen the conversation. Use `git -C {{worktree_path}}` for every git command.

Nothing is committed yet, so review the WORKING TREE, not the branch: `git -C {{worktree_path}} diff HEAD` plus the untracked files listed by `git -C {{worktree_path}} status --short` (read each one).

1. Read the ticket ({{ticket_url}}) and the plan at ~/.claude/plans/{{ticket}}.md (skip the ticket in a no-ticket repo; review against the plan and the user's request).
2. Run `/self-review implementation` on that working-tree diff against the plan and the ticket's acceptance criteria. Skip the plan-gate marker. The self-review is required; report `Duplication: none` or the list (code or rules that now live in more than one place, from its Reuse before writing check). Also check the plan itself against the repo rules (self-review Repo rules), not only the diff against the plan.
2b. Run `~/bin/pr-precheck report --repo {{worktree_path}}` and include its output.
3. Do not run `/code-review` here; the `/pr` step runs it on the real PR.
4. Do NOT edit, commit or push anything.

Return only problems, each marked must-fix, should-fix or defer: file, line, one-sentence defect, failure scenario, confidence. Should-fix findings land in this same PR. Mark one `defer` only when it collides with another open PR (name it: `gh pr list --repo {{repo}} --state open`) or is outside this ticket's scope, and give a proposed follow-up ticket title. Also check the plan's numbered tail: name any step the diff should have covered and did not. If nothing was found, say what you checked.
```

## PR agent (model: opus, general-purpose, name `<key>-pr`)

```
You are finalizing ticket {{ticket}} in the worktree at {{worktree_path}} (repo {{repo}}, branch {{ticket}}). Use `cd {{worktree_path}} && ...` for every command.

Committing and pushing exactly these files is approved: {{approved_files}} (by the user's ship-it, or by the ship-it standing yes after a clean review and passing tests). That approval covers the commit and the push only. Do not stage lock files, .gitignore, or worktree setup noise (CLAUDE.md, AGENTS.md, .claude/ changes).

Run `/pr --review-effort medium`. It commits with the CLAUDE.md commit format, pushes, opens the PR from the repo template, runs the background self code review, and watches CI. Never merge and never start a `~/bin/wait-for` wait or ask about one; the master session starts the wait (the user's ship-it choice or the watch config's standing rule) and merges only through the `watch` skill, with the user's per-PR approval or its Standing merge check. If the self review or CI produces fixes, do NOT apply them and do NOT invoke `/babysit-pr`: report the combined list (CI failures grouped by cause, review findings with file and line, review-bot comments) and stop. The master session dispatches the fix pass under the ship-it approval (the user's, or the standing yes).

Return: commit SHA and message, PR number and URL, final CI state, self review findings and what was applied, every finding you would defer with a proposed ticket title (the master session files the ticket and date), the Decided by default list, and the close-out line for this PR `Done <n> of <m> PR steps. Carried over: <item>, <proposed ticket>, <date>` (or `Carried over: none`), counting the plan's steps up to and including this PR's merge. The tail after the merge (prod check, consumer confirmation, docs) is not carried over here; the master session reports it when the stream reaches done.
```
