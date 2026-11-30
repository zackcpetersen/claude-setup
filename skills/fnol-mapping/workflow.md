# Workflow

`<skill>` is this skill's folder. `<out>` is the run folder. `<repo>` and `<ref>` are the config `Claim model repo` and its ref. Bulk mode changes steps 1, 2, 3, 8, 9 and 10 and adds 3b and 9b: read `bulk.md` alongside this file.

## 0. Set up

1. Read the config (see SKILL.md). Keep its `Question owners` roles for the `owner` column.
2. Pick the mode. An API spec, a JSON Schema or payloads means FNOL. A file layout, a loss run or a bulk file means bulk. If unclear, ask.
3. Pick a customer slug (lowercase, hyphens). `<out>` is `<Output root>/<slug>-mapping/`, or the path the user gave.
4. Refuse a folder that exists and is not empty. Do not read earlier work there.
5. Create the folder, then run `git -C <out> rev-parse --is-inside-work-tree`. If it prints `true`, remove the empty folder and stop: outputs never go inside a repo.

## 1. Inputs

Copy the customer files into `<out>/inputs/` unchanged. Write `inputs/VERSIONS.md`: one line per file with name, version and date received. If the spec and the dictionary disagree on the field list, that is a question, not a guess.

## 2. Source inventory

```
python3 <skill>/inventory.py <spec> <out>/reference/source_fields.csv
```

It reads OpenAPI or JSON Schema (JSON, or YAML with PyYAML) and sample payloads. If PyYAML is missing it prints the `uv run --no-project --with pyyaml python -I ...` line to use instead. Then recount against the dictionary and the samples: run it on each sample to a scratch file and check every sample path is in the inventory. A path in a sample but not the spec is a question.

## 3. Target inventory

Read every configured `Claim model sources` path with `git -C <repo> fetch` then `git -C <repo> show <ref>:<path>`, never from a working tree. If `<repo>` is a plain folder (not a git checkout), read the files directly. Write `reference/targets.csv`:

`path, surface, type, allowed_values, evidence`

Include the service-only inputs (what the service reads beyond the public schema) and the custom-field config for this customer's account if one exists. Every row has evidence (`<path>:<line>`).

## 4. Example integrations

Read each configured `Example integrations` entry (mapper, builders, crosswalks, schema, specs). Write `reference/pattern_notes.md`: how each one handles parties, vehicles, exposures, notes, custom fields, placeholders and test claims, short and cited. These show the shape of an answer. They are not answers to copy.

## 5. Structural rules

Write `structural_rules.csv` (columns in `columns.md`) before any field mapping. Every block that holds a person, organisation, vehicle, injury or damage gets a record, a role and links. Arrays create one record per item. Nested arrays (witnesses under each vehicle) link each child to its parent.

## 6. Field mapping

Write `mapping.csv` by section: claim, people, contact, vehicles, injuries, custom slots, documents. For a spec over about 200 paths, dispatch one sub-agent per section on the config `Judgment model`, each given `columns.md`, `structural_rules.csv`, `targets.csv` and its slice of `source_fields.csv`, then merge. Every path gets a row and a home: a structured target, the raw-payload note, or `No mapping` with a reason and an owner.

## 7. Code crosswalks

Write `code_crosswalk.csv`: every enum value of every coded field. Two codes that mean the same thing map to the same target value, with a note. Set `unknown_value_rule` on every list (A8).

## 8. Validation rules

Write `validation_rules.csv`. Run every pattern, required flag, enum, length and date in the spec through checklist A, and cite the items on each row. A1, A3 and A4 are run on every pattern, every time. Conditional rules ("required when another field is set") get their own `conditional` row, whether they come from the spec, the guide or a sample that breaks them.

## 9. Test cases

Write `test_cases.csv`. At least one `pass` and one `fail` case per rule, plus one per checklist A item that applies. Always add these `flow` cases:
- intake, then the first sync to downstream systems, then read every mapped value back (B1)
- a test claim stays out of assignment, tasks, outreach, letters and feeds (B4)
- an absent and a blank policy number (B5)
- every sample payload run through the proposed rules (A5)

## 10. Touchpoints

Write `touchpoints.md`: one row per checklist B item, walked against the config `Touchpoints` list and the example integrations' footprint (search for an existing integration's name across the claim model repo to find every sibling list, B9). Each row is `needed`, `done` or `N/A` with evidence.

## 11. Questions

Write `questions.md` (format in `columns.md`): one batch, by owner role, early. Each has a proposed default so work goes on while the answer is slow. Mark which ones block go-live. Before asking, check that no source in reach answers it.

## 12. Optional comparison

If someone else already made a mapping, compare row by row only after `mapping.csv` exists, so the two stay independent. List each difference as a question.

## 13. Checks

```
python3 <skill>/check_mapping.py <out> --before-review
```

It writes `<out>/checks.md`, starting with `Mode: before review, not final`. Fix and re-run until it shows 0 problems. `--before-review` skips the `review.md` checks, since that file comes in step 14. This is not the final check.

## 14. Fresh review

Dispatch one read-only sub-agent on the `Judgment model` that has not seen the run. Give it `<out>` and checklist C. Fold its findings in, re-run step 13, then write `review.md`: first the `Waiting on your yes:` line (see `columns.md`), then checklist C with what the skill checked ticked, and what is left for the human engineer. Then run `python3 <skill>/check_mapping.py <out>` again without `--before-review` (bulk: with the same `--mode bulk --data` options). That final run writes `Mode: final` at the top of `checks.md`. The run is done only when `python3 <skill>/check_mapping.py <out> --status` exits 0 (a final `checks.md` with 0 problems).

## 15. Report

Run `check_mapping.py <out> --status` first; if it does not exit 0, go back to step 14. Then tell the user: rows, flagged rows, questions by owner and how many block go-live, touchpoints needed, the output folder, and what needs their yes next (sending the questions, sharing the sheet). Nothing has been sent.
