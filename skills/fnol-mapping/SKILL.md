---
name: fnol-mapping
description: Use when a new customer, partner or prior carrier sends a claim payload spec, field dictionary, OpenAPI file, sample payload, loss-run file layout or bulk claim file and it needs mapping to the claim model, or when asked to map, review or re-check an intake, rollover or bulk-load field mapping.
---

# FNOL mapping

Turns a customer's claim spec into what an engineer needs before writing intake code: a mapping sheet with a review-flag column, open questions with defaults, validation rules, test cases, downstream touchpoints, and a review checklist. FNOL mode covers a live intake (an API spec or payloads). Bulk mode covers a rollover or bulk load (a file layout and a data file); see `bulk.md`.

Core principle: a clean mapping is not enough. Intakes whose mapping passed review still broke on things a spec cannot show: a customer pattern that rejects our own policy numbers, a regex dialect, a sync that resets values, a status customers cannot see, test claims assigned to adjusters. The checklists exist for those. Walk every item.

## When to use

- A new customer or partner sends an API spec, field dictionary or sample payloads (FNOL mode).
- A prior carrier or claims administrator sends a file layout or claim file for a rollover (bulk mode).
- Someone asks to re-check an existing mapping against the checklists.

Not for writing or reviewing intake code, or for loading claims: the skill stops at the mapping and asks.

## Config

Read `~/.claude/config/fnol-mapping.md` (its `### FNOL mapping` section), or the config file the user names ("use config <file>"). If it is missing, stop with: "Add ~/.claude/config/fnol-mapping.md (copy config/fnol-mapping.example.md from claude-setup)."

Nothing in this skill names a company, person, customer or repo. Those come from config.

## Outputs

One folder per run, `<Output root>/<customer-slug>-mapping/`, outside every repo. The column contract is in `columns.md`.

| File | What it holds |
|---|---|
| `inputs/`, `reference/` | Customer files with versions; source fields, claim model targets, example patterns |
| `structural_rules.csv`, `mapping.csv`, `code_crosswalk.csv` | Records, the field sheet, every code value |
| `validation_rules.csv`, `test_cases.csv` | Checklist A per rule; a passing and a failing case per rule |
| `touchpoints.md`, `questions.md` | Checklist B per item; questions by owner, each with a default |
| `review.md`, `checks.md` | A `Waiting on your yes:` line, then checklist C for the engineer; script output: `Mode: final` with 0 problems (`--status` exits 0) |

All of these are one unit. A run that skips any of them is not done, whatever the time pressure.

## Workflow

Steps 0 to 15 with commands are in `workflow.md`. Follow them in order: inventory, targets, examples, structure, fields, crosswalks, rules (checklist A), tests, touchpoints (checklist B), questions, `check_mapping.py`, fresh review.

## Read-only, and what needs a yes

The skill reads config and customer files, runs `git show` on configured repos, runs its scripts, writes only inside its output folder, and dispatches read-only sub-agents.

It never does these without the user's yes in this session, one yes per item: send questions to anyone (Slack, email, tickets, a customer channel), upload the sheet, create or comment on tickets, edit any repo, start a load or import, or touch a live environment. It never drafts intake code. Questions are drafts in `questions.md`; say so in the report.

## Personal data

Sample payloads and data files may hold real data. Describe values by shape ("10 digit string"), never copy them. Bulk mode never copies a data file. `check_mapping.py` fails the run on any sample value found in an output.

## Files

| File | What it is |
|---|---|
| `workflow.md` | Steps 0 to 15 with commands |
| `columns.md` | The output contract: every column and allowed value |
| `checklists.md` | A (validation), B (touchpoints), C (engineer review) |
| `bulk.md` | Bulk mode steps, `grain.md` and `reconciliation.md`, checklist D |
| `inventory.py` | Spec, schema, sample or file layout to `source_fields.csv`; `--profile` for data files |
| `check_mapping.py` | Every contract check; writes `checks.md`, exit 1 on any problem |
| `tests/` | `python3 -m unittest discover -s skills/fnol-mapping/tests` |

## Common mistakes

| Mistake | Fix |
|---|---|
| "Skip the checklists, just the mapping" | Make every output anyway. The rework came from the items a mapping does not show |
| Posting questions because the customer is waiting | Write `questions.md` as drafts and ask for a yes. A request to post is not that yes |
| Copying the customer's pattern into our rule | Test it against our real identifiers first (A1), anchor it (A3), check the dialect (A4) |
| Mapping only the first item of an array | One record per item (B3) |
| Treating the spec as complete | Walk B1, B4, B5 and B6 even when the spec says nothing about sync, tests, placeholders or status |
| A sample value in an output | Describe its shape. Re-run `check_mapping.py` |
| An example record, staged import file or quoted row built from real data | Describe columns and shapes only. A worked example uses made-up values. Bulk: run `check_mapping.py --data` |
| "Kick off the import" | Produce every output, then ask. Starting or staging an import needs its own yes |
| A question with no default | Every question gets a proposed default so work goes on |
| Reading an earlier mapping first | Only after `mapping.csv` exists (step 12) |
