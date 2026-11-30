# Output contract

Every run writes the same files with the same columns, so one reviewer checklist and one script (`check_mapping.py`) work on every run. CSV files are written with Python's `csv` module (proper quoting), UTF-8, plain hyphens only.

## mapping.csv

One row per source path at least. Add a second row for the same path only to give a different rule for one place it is used (set `applies_to`).

| Column | What goes in it |
|---|---|
| `source_path` | The path exactly as in `reference/source_fields.csv` (`driver.phones.mobile.number`, `otherParties[].insurer.companyName`) |
| `applies_to` | Blank, or one path prefix this row overrides (the same `Phone` block used under `mobile` and `home`) |
| `target` | Where the value lands. Blank when it is not stored as a structured value. Several targets joined with ` + ` |
| `target_surface` | `public` (the public create-claim schema), `service_only` (read by the service but not in the public schema), `custom_field` (an id already in the account's custom field config), `new` (needs a new field, id or code change), or blank when `target` is blank |
| `mapping_status` | Exactly one of the status values below |
| `transform` | Plain English rule: format change, crosswalk name, split, merge, constant, or for `No mapping` why and where the value goes instead |
| `code_list` | The crosswalk name in `code_crosswalk.csv` when the field is coded, else blank |
| `in_raw_note` | `Yes` when the value survives only in a raw-payload note, else `No` |
| `personal_data` | `Yes` for names, contact details, addresses, dates of birth, ID and license numbers, plates, VINs, locations, document links and free text. Else `No` |
| `confidence` | `High`, `Medium` or `Low` |
| `review_flag` | `Yes` or `No` (rules below) |
| `review_reason` | Blank when `review_flag` is `No`, else one of the reasons below |
| `open_question` | Set only when a person must decide. The same question also goes in `questions.md` |
| `owner` | Required when `open_question` is set: one owner role from config `Question owners` |
| `evidence` | Where the target came from: `<repo path>:<line>`, a spec pointer like `spec:#/components/schemas/Vehicle`, or `targets.csv:<row>` |

Status values:

| Status | Use when |
|---|---|
| `Direct` | Same meaning and format |
| `Transform` | Needs a format change, crosswalk, split or merge |
| `Partial` | Only part of the meaning survives |
| `Structural` | Creates or links a record (a party, a vehicle, an exposure) but holds no value itself |
| `Container` | An object or array whose children carry the data, with no structural job |
| `No mapping` | Not stored as a structured value. `transform` says why and where it goes (raw note, dropped) and who agreed |
| `Out of scope` | API plumbing, not claim data (auth, message ids used only for retries) |

Review flag rules. `review_flag` is `Yes` when any of these hold, and `check_mapping.py` fails the run when one is missed:
- `target_surface` is `service_only` or `new`
- `confidence` is `Low`
- `personal_data` is `Yes`
- `mapping_status` is `No mapping` or `Partial`

Review reasons (pick the most important): `repeated_party`, `custom_field`, `code_crosswalk`, `split_merge`, `personal_data`, `no_target`, `new_target_needed`, `service_only_target`, `low_confidence`, `ambiguous`.

Record anchors in `target`. A field inside a block that creates a record names that record, not an absolute path:
- `{party}.` the party record the enclosing block creates (`{party}.first_name`)
- `{vehicle}.` the vehicle record (`{vehicle}.make`)
- `{exposure}.` the exposure record (`{exposure}.injury_description`)
- no anchor means a claim-level path (`date_of_loss`, `additional_fields.<id>`)

## structural_rules.csv

`source_block, creates, role, record_id_rule, links_to, per_item, evidence`

- `creates`: `party`, `vehicle`, `exposure`, `note`, `document` or `none`.
- `per_item`: `Yes` for arrays. Every item creates a record, never only the first.
- `record_id_rule`: how the record id is built so it is the same on a re-send.

## code_crosswalk.csv

`code_list, source_path, source_value, source_label, target, target_value, unknown_value_rule, note`

One row per customer code value. A value with no target value gets a blank `target_value` and a reason in `note`. `unknown_value_rule` says what happens to a value not in the list (reject, map to other, store raw and flag).

## validation_rules.csv

`rule_id, source_path, kind, customer_rule, our_rule, checklist, on_failure, evidence`

- `kind`: `pattern`, `required`, `enum`, `length`, `format`, `date`, `conditional`, `not_applicable`.
- `customer_rule`: what the customer's spec says, unchanged.
- `our_rule`: what we enforce. It may differ from the customer's, and the row says why.
- `checklist`: the checklist A items this rule was run through, separated by `;` (`A1;A3;A4`). Every A item appears on at least one row. An item that does not apply gets one `not_applicable` row saying why.
- `on_failure`: `reject 400`, `reject 422`, `accept and flag`, `store placeholder`, or another named action.

## test_cases.csv

`case_id, rule_ids, kind, proves, input_shape, expected`

- `rule_ids`: the `rule_id`s this case tests, separated by `;`. Blank for flow cases.
- `kind`: `pass`, `fail` or `flow` (end to end: intake then sync, a test claim kept out of work queues).
- `input_shape`: the input described by shape ("policy number with two hyphens, 14 characters"), never a sample value.
- Every rule in `validation_rules.csv` (except `not_applicable`) has at least one `pass` case and one `fail` case.

## questions.md

The first line is exactly `# Questions (drafts, not sent; sending needs a yes)`. Then one block per question, grouped under a `## <owner role>` heading:

```
### Q3. Will certification claims come to the production endpoint with a test marker?
- Owner: customer contact
- Default: treat claims with the test marker as test claims and keep them out of work queues
- Blocks go-live: Yes
- Why: <one line, with the field path or checklist item>
```

Every question has an owner, a default and a go-live line. Nothing a source can answer is asked.

## touchpoints.md

A table with one row per checklist B item (and D in bulk mode), in order:

```
| Item | Status | Evidence or question |
|---|---|---|
| B1 Round trip | needed | sync service <path>:<line> copies party fields; test case F2 |
```

`Status` is `needed`, `done` or `N/A`. `N/A` needs a reason.

## review.md

The first line names what waits on the user's yes, for example `Waiting on your yes: send the questions in questions.md, share the sheet`. Then checklist C from `checklists.md`, with what the skill could check ticked and the rest left for the engineer.
