# Checklists

Each rule is one line plus the check that proves it. A rule is answered with evidence (a file and line, a rule row, a test case) or with a question in `questions.md`. "Looks fine" is not an answer.

Most of these come from rework on intakes whose mapping had already passed engineer review. A spec cannot show them, so reading the spec carefully does not catch them. Walk every item even when the spec looks clean.

## A. Contract and validation rules

Run on every pattern, required flag, enum and length in the spec. Cite the items on each `validation_rules.csv` row.

| # | Rule | Check that proves it |
|---|---|---|
| A1 | The customer's patterns are input, not truth. Test each identifier pattern against the identifiers we issue them (policy numbers, account ids, claim numbers), which can hold hyphens, letters or a length the pattern rejects | A rule row that names the real identifier shape, and a `pass` case with that shape |
| A2 | Optional means the field may be absent, null or empty. Allow all three, and name what we store instead | `pass` cases for absent, null and empty string on optional fields |
| A3 | Every pattern is anchored `^...$`, and its ranges are real (hours 00 to 23, minutes 00 to 59, months 01 to 12) | `fail` cases for hour 24 and for text around a valid value |
| A4 | Pattern dialect: JSON Schema patterns are ECMA-262, but many validators use their own regex engine where `^` and `$` match at any line break. Find the dialect our validator uses | `fail` cases for a value with an embedded line break and one with a trailing line break, run against the anchored pattern |
| A5 | Free-text fields (descriptions, names, comments, addresses) carry no pattern tighter than a length | Every sample payload run through the proposed rules, with the result in a test case |
| A6 | A generated schema is fixed in its generator (overrides), never by hand, and the generator pins the contract version | Touchpoint naming the generator and the version pin |
| A7 | Times and dates: say which time zone each value is in, what a future date does, and what a bad value does | A rule row per date and time field naming the zone |
| A8 | Unknown code values: say what each crosswalk does with a value it does not know | `unknown_value_rule` set on every crosswalk |
| A9 | Errors come back in the customer's agreed shape, with the right status (401 bad credentials, 403 not allowed, 400 or 422 bad payload) | A rule row and a `fail` case per status |

## B. Downstream touchpoints

Walk each item against the config `Touchpoints` list and the example integrations' footprint. One row per item in `touchpoints.md`.

| # | Rule | Check that proves it |
|---|---|---|
| B1 | Round trip: every mapped value survives the first and later syncs to downstream systems. A sync can overwrite intake values with defaults (gender reset to unknown, opt-in reset to false) | A `flow` test: intake, then sync, then read every mapped value back |
| B2 | Every field has a home. An allow-list (raw-payload note, log filter) is checked by full path. List what it drops and get a keep or drop decision per item (other-insurer contact details, a second address) | A list of dropped paths, each with a decision or a question |
| B3 | Arrays: every item is mapped, not only the first (people, phones, responders, vehicles, witnesses) | `per_item` `Yes` in `structural_rules.csv`, and a test with two items |
| B4 | Test claims: before the customer's first test, agree how a test claim is marked, and confirm it stays out of assignment, tasks, outreach, letters, reports and data feeds. Existing filters may match text (a claim number containing "test"), not a flag | A question to the customer, a touchpoint per place, and a `flow` test |
| B5 | Placeholders (no policy number, unknown values) do not collide with other rules: a test-claim filter that matches the text, or a policy link that fails and leaves the claim unattached | A rule row naming the placeholder, and a test with an absent and a blank policy number |
| B6 | Starting status: what status a new claim lands in, and whether each customer-facing view shows it by default | A touchpoint naming the status and each view |
| B7 | Custom field level: claim, exposure or party, matching where fields of the same kind already live. A config move ships with the intake change | Level named per custom field in `mapping.csv` |
| B8 | Personal data: logs and error trackers mask the payload. Raw-payload storage keeps only allowed paths. The warehouse handles the new source before production credentials go out | A touchpoint per place |
| B9 | Sibling lists: a new source, account or enum value is added everywhere its siblings appear (enums, account maps, opt-out sets, seeds, schedules) | A search for an existing sibling's name, with every hit listed |
| B10 | Documents: links that expire are fetched in time, and a rescue job retries | A touchpoint naming the fetch and the retry |

## C. Engineer review (copied into `review.md`)

1. Spot-read 20 mapped rows across sections and 10 flagged rows. Is the target right, and is the transform plain and complete?
2. Every structural rule creates the right record, with the right role and links. Bulk mode: the grain in `grain.md` holds against the profile.
3. Every checklist A and B item (and D in bulk mode) is answered with evidence or a question. Bulk mode: `reconciliation.md` names every count and total.
4. Every question has one owner role and a default, and nothing a source could answer is asked.
5. `checks.md` starts with `Mode: final` and shows 0 problems (`check_mapping.py <out> --status` exits 0), and no sample value appears in any output. A `Mode: before review, not final` file does not count.
6. Name what you did not review.
