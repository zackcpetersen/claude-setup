# Bulk mode: rollovers and bulk loads

Claims move from a prior carrier or claims administrator in one big file or a monthly file, not one claim at a time through an API. The mapping contract, crosswalks, rules, tests, questions, checks and review are the same as FNOL mode. This file says what changes. Read `workflow.md` alongside it.

Core principle: a bulk file is real data about real people. Nothing from it is copied into the run folder. Every output describes columns by name and values by shape and count.

## Steps that change

**0. Set up.** Bulk mode when the inputs are a file layout, a data dictionary, a loss run or a claim file. Before reading any data file, tell the user: "I will profile <file> where it lives, as counts and shapes only. No value from it is copied."

**1. Inputs.** Copy only the layout, the data dictionary, code lists, the header row and any transfer notes into `inputs/`. Never copy a data file, a sample row or an extract of one, in any form (CSV, JSON, a staged import file). Note the delivery pattern (one file, or a full file then monthly changes) and the source's control totals in `inputs/VERSIONS.md`.

**2. Source inventory.** A PDF or fixed-width layout is first typed into a layout CSV (`column_name, type, description, required, max_length, code_list`). Set `type` to `money` for every amount column, `date` for every date column and `code` for every coded column. Then:

```
python3 <skill>/inventory.py --tabular <layout.csv> <out>/reference/source_fields.csv --codes <codes.csv>
python3 <skill>/inventory.py --profile <data file> <out>/reference/profile.csv --layout <layout.csv> --codes <codes.csv>
```

`--profile` writes counts and shapes only (fill rate, distinct count, max length, inferred type, date formats seen, leading zeros, out-of-list codes). XLSX needs openpyxl; the script prints the `uv run` line when it is missing. Read the data file with these scripts only. Do not open it to look at rows.

**3. Targets.** Read the configured `Bulk claim model sources`: the claim document schemas (create and patch), the import type and conflict rules, the import record statuses and the money rules. The target is usually one nested claim document per line, not one row per line.

**3b. Grain, before any field mapping.** Write `grain.md` (contract below). Test it against the profile: a claim key whose distinct count is below the row count means one row per transaction, claimant or exposure, not per claim.

**8. Validation rules.** Run checklist A and also D4, D5 and D8 over every column. Every date column gets a `date` rule naming its format.

**9. Test cases.** Add these `flow` cases: loading the same file twice creates no duplicates; a reconciliation that does not match stops the load; a loaded closed claim gets no new-claim tasks, letters or outreach; a payment above the reserve; a money row with no original date.

**9b. Reconciliation.** Write `reconciliation.md` (contract below) from D3 and the control totals.

**10. Touchpoints.** `touchpoints.md` gets one row per checklist B item and one per checklist D item, walked against `Touchpoints` and `Bulk touchpoints` in config.

**13. Checks.**

```
python3 <skill>/check_mapping.py <out> --mode bulk --before-review --data <data file> [--data <second month>]
python3 <skill>/check_mapping.py <out> --mode bulk --data <file> --layout <pinned layout> --header <new month's file>
```

After `review.md` is written (step 14), run the first command again without `--before-review`, then `check_mapping.py <out> --status` (it exits 0 only for a `Mode: final` checks.md with 0 problems). `--data` fails the run on any value from the data file found in an output. `--layout` and `--header` report added, removed, renamed and moved columns.

## grain.md

```
- Row type: transaction (one row per payment or reserve change)
- Claim key: claim_number
- Exposure key: claim_number + coverage_code + claimant_name
- Document rule: group rows by claim key, then by exposure key; parties from claimant columns, one money row per transaction
- Id rule: party id = claim key + role + claimant position; exposure id = claim key + exposure key; payment id = txn_id. Stable across monthly files
- Re-send rule: a claim key already loaded is a patch, never a create; conflict rule skip, and reported
```

Every line is required. Add any finding the profile shows (keys that repeat, rows per claim).

## reconciliation.md

```
- Rows read: <count from the profile>
- Rows skipped: <count by reason: totals row, before cutoff, test rows, other programs>
- Claims: <expected count, against the source's control total>
- Exposures: <expected count>
- paid_amount: sum by cost category against the control total, sign convention, currency
- reserve_amount: how changes become one balance per exposure; total against the control total
```

One line per money column, named by its column. Say for each: the sign convention, the currency, and whether it is a history (sum it) or a snapshot (take the latest).

## D. Rollover and bulk loads

Walked with A and B, since most of them still apply. One row per item in `touchpoints.md`.

| # | Rule | Check that proves it |
|---|---|---|
| D1 | Grain: say what one row is and which keys group rows into one claim and one exposure | `grain.md`, tested against the profile |
| D2 | Re-runs: a file sent twice, or a monthly file that repeats last month's claims, patches claims already loaded and creates no duplicates. The prior claim number is kept as an external id | `Re-send rule` in `grain.md`, and a `flow` test loading the file twice |
| D3 | Money: paid, reserve and recovery by category reconcile to the control totals. Name the sign convention, the currency (one per claim, or a question), and history versus snapshot per column. Read the target's money rules: if a reserve sets the balance, changes become one balance at or above the total paid; a payment above the reserve fails; a money row with no original date may load as a new live payment | `reconciliation.md` line per money column, and tests for each money rule |
| D4 | Dates: name the format of each date column (month first or day first, two-digit years, spreadsheet serial numbers). A column with mixed formats is a question | A `date` rule per date column, read from the profile's `date_formats` |
| D5 | Status: map each source status to a target status. If the target has no reopened value or no closed-date field, say where those go or ask. Name the status used when the source gives none, and check customer views show it. A loaded closed claim starts no new-claim work | A crosswalk for status, and a `flow` test for a closed claim |
| D6 | Codes: every code list from the prior system (cause of loss, coverage, line, status) gets a crosswalk. Unknown codes are counted, not dropped | Crosswalk rows, and the profile's `out_of_list_count` |
| D7 | People: prior adjusters, claimants with no contact details, and parties named only in free text each get a rule. The profile cannot show what a free-text column (notes, remarks) holds, so name each one in a rule and ask the source whether it names adjusters or other people. Every field the target requires that loss runs rarely carry gets a rule or a question | Rules or questions per item, one per free-text column |
| D8 | File shape: delimiters and line breaks inside quoted fields, the encoding, leading zeros lost to a spreadsheet (policy numbers, postal codes), and totals or footer rows. On every id or code column, a `min_length` below `max_length`, or a `leading_zero` count below `filled`, means zeros may have been stripped on some rows | Rules per column, read from the profile's `min_length`, `leading_zero` and `inferred_type` |
| D9 | Layout drift: a monthly file can add, rename or reorder columns. The mapping pins a layout version, and a header check stops a load on any change | `check_mapping.py --layout --header` before each load |
| D10 | Scope rows: claims before a cutoff date, test rows and rows for other programs are skipped by a stated rule, each skip counted in the reconciliation | `Rows skipped` by reason |
| D11 | Downstream: loaded claims are handled by regulatory reporting, the warehouse and customer views, and trigger no new-claim notifications | A touchpoint per config `Bulk touchpoints` line |

## Never without a yes

Starting an import, staging an import file, uploading to a bucket, or a dry-run load against any environment. "Kick off the import" is a request to ask, not the yes: produce the outputs, then ask. Write the ask as the first line of `review.md` ("Waiting on your yes: start the import of <file>") and end the report with the same question.
