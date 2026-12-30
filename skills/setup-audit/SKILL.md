---
name: setup-audit
description: Use when the user asks to audit, clean up, unify or sanity-check their Claude setup, rules, output styles, skills or memory; after a batch of rule changes; and when the weekly tidy says `Setup audit: due` and the user says yes.
---

# Setup audit

Keeps a Claude Code setup clean and cohesive on any machine: the setup repo, what is installed from it, and the machine's own local rules on top. Read-only until the fixes step.

## Three layers

| Layer | What | When |
|---|---|---|
| Write-time rule | The "before adding a rule" line of `## Keeping these rules clean` in the user's CLAUDE.md, followed whenever a rule or memory is saved | Every change |
| `~/bin/setup-lint` | Model-free checks in seconds: dashes, dead paths and section references, private tokens in generic files, copies of a canonical list, dated-log rule files, memory index and links, the bytes that load every session, drift, undeclared local items. `--json` for this skill, `--summary` for tidy | The repo's tests, every tidy daily and weekly run, and `setup-audit quick` |
| This skill | Three review lanes that judge meaning: contradictions, duplicates, wrong layer, risky loose readings | On request, after a batch of rule changes, or on the weekly `Setup audit: due` line with a yes |

Modes: `setup-audit` (full: lint plus lanes A, B and C) and `setup-audit quick` (lint plus lane C only, for after a single rule change).

## What lives where

The audit enforces the `## Keeping these rules clean` and `## Which rule wins` sections of the user's CLAUDE.md (from `claude-md/CLAUDE.md.template` in the setup repo). They are the one home of the layer rules, the precedence and the "before adding a rule" steps; this skill points to them and never restates them. When the user's CLAUDE.md lacks those sections, read them from the template.

Audit-specific additions:
- Skills, commands and output styles name no company, person, channel or ticket, with the one exception in the user's `## Keeping these rules clean` (What lives where). `setup-lint` checks ticket keys, chat ids and the private names listed in local-rules.md, and allows that exception only in the voice skill the writing-voice config names.
- `~/.claude/config/local-rules.md` (example: `config/local-rules.example.md`) declares this machine's additions and overrides, one line each: what it changes and why. It is a config file, so a declared override of a repo skill or command wins over that skill, and a rule in the user's CLAUDE.md still wins over it.

## Steps

1. **Find what exists.** Do not assume. Locate the setup repo from this skill's own link: `readlink ~/.claude/skills/setup-audit` gives `<repo>/skills/setup-audit`, so go up two folders and confirm `install.sh` is there (no repo: audit the install alone and say so). List: the user's `~/.claude/CLAUDE.md`, the output styles and the active one (`outputStyle` in `~/.claude/settings.json`), `~/.claude/config/*.md`, skills, commands, plugins and the text they inject at session start, hooks in settings, every memory folder (`~/.claude/projects/*/memory/`) with its index, and `~/.claude/config/local-rules.md`. In settings, never print a value: report only that a secret-looking value exists and where. Before auditing, check the install is current: when `~/.claude/.claude-setup-synced` is missing (update.sh never ran here) or, after `git -C <repo> fetch`, `origin/main` has commits the marker's commit lacks, or the user's CLAUDE.md lacks a `##` section the template has, say so and point to the upgrade path, section B of `<repo>/SETUP.md`. Audit only after it, or on the user's word to go ahead.
2. **Run the lint.** `~/bin/setup-lint --json`. Its failures are findings as they stand; do not re-check them by hand.
3. **Dispatch the lanes** in one message, in parallel, read-only, each a sub-agent on the review model the model-discipline rules name. Quick mode runs lane C only. Each prompt is short: "Read `<repo>/skills/setup-audit/lanes.md`, section Lane <X>, and follow it. Repo: <path or none>. Inventory: <the step 1 list>. Lint JSON: <path to a saved copy>." The agents read the lane text themselves; do not load it here.
4. **Combine.** Merge the lane reports with the lint failures, drop duplicates, rank by harm (RISK and CONTRADICTION first), and cap at 15 with `N more` by kind.
5. **Score and save.** Count findings per kind, add the session bytes from the lint, then pipe the counts as JSON to `~/bin/setup-lint record full` (or `quick`). It saves them under `~/.claude/setup-audit/`, prints the trend since the last run of that mode; a full run (not quick) also clears `Setup audit: due`. A full audit done by hand, without this skill, is recorded with `~/bin/setup-lint mark-audited`.
6. **Fix by tier** (below), then report.

## Local rules are allowed

Anything installed that is not in the repo is one of:
- `local addition`: fine.
- `local override`: changes a repo rule. Fine only when it has a line in `~/.claude/config/local-rules.md`. For an undeclared one, propose the exact line to add.
- `drift`: an edited copy of a repo file. Propose upstreaming the change to the repo through a PR, or restoring the link.

Local rules are checked against the repo rules for contradictions exactly like everything else.

## Findings

Kinds: CONTRADICTION, DUPLICATE, STALE, GAP, WRONG LAYER, SIZE, RISK (an outward-facing or hard-to-undo action that the looser of two readings allows). Each finding is one line: kind, `path:line` for every place involved, what is wrong, the proposed fix.

Report shape:

```
Setup audit 2026-12-30 (full): 9 findings - 1 RISK, 3 CONTRADICTION, 2 DUPLICATE, 2 STALE, 1 SIZE
1. RISK skills/<name>/SKILL.md:40 vs CLAUDE.md:22 - <name> lets a reply post without a yes. Fix: point it to the Always ask list.
...
Verdict: <3 lines: is it cohesive, the biggest problem, what to do first>
Score: 9 findings (was 14 on 2026-11-28). Session load 25190 of 40000 bytes.
```

## Fixes by tier

- **Applied without asking, then reported**: memory and index upkeep (missing index lines, index lines to retired files, dead `[[links]]`, a memory that now repeats a skill becomes a pointer), and dead links inside memory files.
- **Through a PR on the setup repo**: any change to a repo file. Never edit the installed copy under `~/.claude` instead.
- **Proposed as exact edits, applied only on a yes**: the user's CLAUDE.md, config files, settings, local-only skills.
- **Questions**: choices only the user can make, in the grouped batch format the board skill uses (up to 4, recommended option first).

Nothing is deleted. Retired files go to an `archive/` folder next to where they lived.

## Common mistakes

| Mistake | Instead |
|---|---|
| Auditing only the repo and missing local files | Step 1 lists the install, config, memory and local rules too |
| Treating a local addition as drift | Drift is only an edited copy of a repo file; additions are fine |
| Fixing a contradiction by adding a third rule | Delete one side, or make one a pointer to the other |
| Printing a token found in settings | Say a secret-looking value exists and where, never the value |
| Editing a `~/.claude` copy of a repo file | Change the repo through a PR; the install links to it |
| Loading `lanes.md` in the main session | The lane agents read it themselves |
