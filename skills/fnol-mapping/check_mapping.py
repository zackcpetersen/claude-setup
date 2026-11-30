"""Check a fnol-mapping run folder against the output contract in columns.md.

Usage:
  python3 check_mapping.py <out> [--sample <payload.json> ...]
  python3 check_mapping.py <out> --mode bulk [--data <data file> ...]
                           [--layout <pinned layout or header> --header <new file>]

Without --sample, every JSON file in <out>/inputs/ that is not a spec (no
`openapi`, `swagger` or `$schema` key) is treated as a sample payload.

Bulk mode adds: grain.md and reconciliation.md lines, a date source on every money
row, a date format rule for every date column, crosswalk rows for every code column,
checklist D rows in touchpoints.md, a scan of every output for values from each
--data file, and with --layout and --header, a report of added, removed, renamed or
moved columns.

review.md must start with a "Waiting on your yes:" line that names what waits. At step
13 it does not exist yet: run with --before-review there (checks.md then starts with
"Mode: before review, not final"), then again without it once review.md is written
(checks.md starts with "Mode: final"). `--status` exits 0 only for a final checks.md with
0 problems; the run is not done until it does.

Writes <out>/checks.md and exits 1 when there is any problem, 0 when there is none.
Problems name files, paths and rows, never a value from a sample. The sample and
data scans skip short values (under 4 characters), enum values, spec examples, and
values the spec itself prints in a path or description.
"""
import argparse
import csv
import json
import os
import re
import sys

MAPPING_COLUMNS = ["source_path", "applies_to", "target", "target_surface", "mapping_status",
                   "transform", "code_list", "in_raw_note", "personal_data", "confidence",
                   "review_flag", "review_reason", "open_question", "owner", "evidence"]
STATUSES = {"Direct", "Transform", "Partial", "Structural", "Container", "No mapping",
            "Out of scope"}
SURFACES = {"public", "service_only", "custom_field", "new", ""}
REASONS = {"repeated_party", "custom_field", "code_crosswalk", "split_merge", "personal_data",
           "no_target", "new_target_needed", "service_only_target", "low_confidence",
           "ambiguous"}
YES_NO = {"Yes", "No"}
CONFIDENCE = {"High", "Medium", "Low"}

REQUIRED_FILES = {
    "reference/source_fields.csv": ["path", "enum", "example"],
    "reference/targets.csv": ["path", "surface", "evidence"],
    "structural_rules.csv": ["source_block", "creates", "role", "record_id_rule", "links_to",
                             "per_item", "evidence"],
    "mapping.csv": MAPPING_COLUMNS,
    "code_crosswalk.csv": ["code_list", "source_path", "source_value", "target",
                           "target_value", "unknown_value_rule", "note"],
    "validation_rules.csv": ["rule_id", "source_path", "kind", "customer_rule", "our_rule",
                             "checklist", "on_failure", "evidence"],
    "test_cases.csv": ["case_id", "rule_ids", "kind", "proves", "input_shape", "expected"],
    "touchpoints.md": None,
    "questions.md": None,
    "review.md": None,
}
REVIEW_LINE = "Waiting on your yes:"
MODE_FINAL = "Mode: final"
MODE_BEFORE = "Mode: before review, not final"
CHECKLIST_A = [f"A{i}" for i in range(1, 10)]
CHECKLIST_B = [f"B{i}" for i in range(1, 11)]
TOUCH_STATUS = {"needed", "done", "n/a"}
QUESTIONS_TITLE = "# Questions (drafts, not sent; sending needs a yes)"
DASHES = ("\u2013", "\u2014")
MIN_VALUE_LEN = 4


class Report:
    def __init__(self, final=True):
        self.sections = []
        self.final = final

    def section(self, title):
        items = []
        self.sections.append((title, items))
        return items

    @property
    def problems(self):
        return sum(len(items) for _, items in self.sections)

    def markdown(self):
        mode = MODE_FINAL if self.final else MODE_BEFORE
        lines = [mode, "", "# Checks", "", f"Problems: {self.problems}", ""]
        for title, items in self.sections:
            lines.append(f"## {title}: {len(items)}")
            lines += [f"- {i}" for i in items]
            lines.append("")
        return "\n".join(lines)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames or [], [
            {k: (v or "").strip() for k, v in row.items() if k is not None} for row in reader]


def norm_path(p):
    p = re.sub(r"^\{[a-z_]+\}\.", "", p.strip())
    return p.replace("[]", "")


def split_list(value, sep=";"):
    return [v.strip() for v in value.split(sep) if v.strip()]


def check_files(out, rep, before_review=False):
    items = rep.section("Required files and columns")
    data = {}
    for name, cols in REQUIRED_FILES.items():
        if before_review and name == "review.md":
            continue
        path = os.path.join(out, name)
        if not os.path.exists(path):
            items.append(f"{name} is missing")
            continue
        try:
            if cols is None:
                with open(path, encoding="utf-8") as f:
                    data[name] = f.read()
                continue
            header, rows = read_csv(path)
        except UnicodeDecodeError:
            items.append(f"{name} is not UTF-8; write outputs as UTF-8")
            continue
        missing = [c for c in cols if c not in header]
        if missing:
            items.append(f"{name} lacks columns: {', '.join(missing)}")
        data[name] = rows
    return data


def check_coverage(data, rep):
    items = rep.section("Coverage")
    if "reference/source_fields.csv" not in data or "mapping.csv" not in data:
        return
    sources = [r["path"] for r in data["reference/source_fields.csv"]]
    rows = data["mapping.csv"]
    mapped = {r.get("source_path", "") for r in rows}
    for p in sources:
        if p not in mapped:
            items.append(f"no mapping row for source path {p}")
    known = set(sources)
    seen = set()
    for i, r in enumerate(rows, start=2):
        key = (r.get("source_path", ""), r.get("applies_to", ""))
        if key in seen:
            items.append(f"mapping.csv row {i}: duplicate row for {key[0]} {key[1]}".rstrip())
        seen.add(key)
        if key[0] not in known:
            items.append(f"mapping.csv row {i}: source path {key[0]} is not in source_fields.csv")


def check_values(data, rep):
    items = rep.section("Allowed values and flags")
    for i, r in enumerate(data.get("mapping.csv", []), start=2):
        where = f"mapping.csv row {i} ({r.get('source_path', '')})"
        status, surface = r.get("mapping_status", ""), r.get("target_surface", "")
        if status not in STATUSES:
            items.append(f"{where}: mapping_status must be one of the status values")
        if surface not in SURFACES:
            items.append(f"{where}: target_surface must be public, service_only, custom_field, "
                         "new or blank")
        if r.get("target") and not surface:
            items.append(f"{where}: target is set but target_surface is blank")
        if not r.get("target") and surface:
            items.append(f"{where}: target_surface is set but target is blank")
        for col in ("in_raw_note", "personal_data", "review_flag"):
            if r.get(col, "") not in YES_NO:
                items.append(f"{where}: {col} must be Yes or No")
        if r.get("confidence", "") not in CONFIDENCE:
            items.append(f"{where}: confidence must be High, Medium or Low")
        must_flag = []
        if surface in ("service_only", "new"):
            must_flag.append(f"target_surface {surface}")
        if r.get("confidence") == "Low":
            must_flag.append("Low confidence")
        if r.get("personal_data") == "Yes":
            must_flag.append("personal data")
        if status in ("No mapping", "Partial"):
            must_flag.append(status)
        flag = r.get("review_flag")
        if must_flag and flag != "Yes":
            items.append(f"{where}: review_flag must be Yes ({', '.join(must_flag)})")
        reason = r.get("review_reason", "")
        if flag == "Yes" and reason not in REASONS:
            items.append(f"{where}: flagged row needs a review_reason from the list")
        if flag == "No" and reason:
            items.append(f"{where}: review_reason is set on an unflagged row")
        if r.get("open_question") and not r.get("owner"):
            items.append(f"{where}: open_question has no owner")


def check_targets(data, rep):
    items = rep.section("Targets")
    if "reference/targets.csv" not in data:
        return
    known = {norm_path(r["path"]) for r in data["reference/targets.csv"]}

    def found(target):
        target = target.strip()
        if re.match(r"^\{[a-z_]+\}\.", target):
            # An anchored target names a field on a record; any record path ending in it counts.
            rest = norm_path(target)
            return any(k == rest or k.endswith("." + rest) for k in known)
        return norm_path(target) in known

    for i, r in enumerate(data.get("mapping.csv", []), start=2):
        if r.get("target_surface") == "new" or not r.get("target"):
            continue
        for t in r["target"].split(" + "):
            if not found(t):
                items.append(f"mapping.csv row {i} ({r.get('source_path', '')}): target {t.strip()} "
                             "is not in targets.csv; add it with evidence or mark the row new")


def check_crosswalks(data, rep):
    items = rep.section("Code crosswalks")
    rows = data.get("code_crosswalk.csv")
    if rows is None:
        return
    have = {(r.get("source_path", ""), r.get("source_value", "")) for r in rows}
    for f in data.get("reference/source_fields.csv", []):
        for value in split_list(f.get("enum", ""), "|"):
            if (f["path"], value) not in have:
                items.append(f"enum value {value} of {f['path']} has no crosswalk row")
    for i, r in enumerate(rows, start=2):
        if not r.get("unknown_value_rule"):
            items.append(f"code_crosswalk.csv row {i}: unknown_value_rule is blank")


def check_rules_and_tests(data, rep):
    items = rep.section("Validation rules and test cases")
    rules = data.get("validation_rules.csv")
    tests = data.get("test_cases.csv")
    if rules is None or tests is None:
        return
    cited = set()
    ids = set()
    for i, r in enumerate(rules, start=2):
        rid = r.get("rule_id", "")
        if not rid:
            items.append(f"validation_rules.csv row {i}: rule_id is blank")
        elif rid in ids:
            items.append(f"validation_rules.csv row {i}: duplicate rule_id {rid}")
        ids.add(rid)
        cited.update(split_list(r.get("checklist", "")))
    for a in CHECKLIST_A:
        if a not in cited:
            items.append(f"checklist item {a} is not cited on any validation rule "
                         "(add a not_applicable row if it does not apply)")
    kinds = {}
    for t in tests:
        for rid in split_list(t.get("rule_ids", "")):
            kinds.setdefault(rid, set()).add(t.get("kind", ""))
    for r in rules:
        rid = r.get("rule_id", "")
        if not rid or r.get("kind") == "not_applicable":
            continue
        got = kinds.get(rid, set())
        if "pass" not in got:
            items.append(f"rule {rid} has no passing test case")
        if "fail" not in got:
            items.append(f"rule {rid} has no failing test case")
    for t in tests:
        for rid in split_list(t.get("rule_ids", "")):
            if rid not in ids:
                items.append(f"test case {t.get('case_id', '')} names unknown rule {rid}")


def check_touchpoints(data, rep, items_wanted=CHECKLIST_B, title="Touchpoints"):
    items = rep.section(title)
    text = data.get("touchpoints.md")
    if text is None:
        return
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        m = re.match(r"([A-Z]\d+)\b", cells[0])
        if m:
            rows[m.group(1)] = cells
    for item in items_wanted:
        cells = rows.get(item)
        if cells is None:
            items.append(f"touchpoints.md has no row for {item}")
        elif cells[1].lower() not in TOUCH_STATUS:
            items.append(f"touchpoints.md row {item}: status must be needed, done or N/A")
        elif cells[1].lower() == "n/a" and (len(cells) < 3 or not cells[2]):
            items.append(f"touchpoints.md row {item}: N/A needs a reason")


def check_questions(data, rep):
    items = rep.section("Questions")
    text = data.get("questions.md")
    if text is None:
        return
    if not text.startswith(QUESTIONS_TITLE):
        items.append(f"questions.md must start with '{QUESTIONS_TITLE}'")
    blocks = re.split(r"(?m)^### ", text)[1:]
    for b in blocks:
        title = b.splitlines()[0].strip()
        qid = title.split(".")[0]
        fields = dict(re.findall(r"(?m)^- (Owner|Default|Blocks go-live):[ \t]*(.*)$", b))
        if not fields.get("Owner", "").strip():
            items.append(f"question {qid} has no owner")
        if not fields.get("Default", "").strip():
            items.append(f"question {qid} has no default")
        if fields.get("Blocks go-live", "").strip() not in YES_NO:
            items.append(f"question {qid} needs 'Blocks go-live: Yes' or 'No'")


def check_review(data, rep):
    items = rep.section("Review")
    text = data.get("review.md")
    if text is None:
        return
    first = next((line.strip() for line in text.splitlines() if line.strip()), "")
    if not first.startswith(REVIEW_LINE) or not first[len(REVIEW_LINE):].strip(" .:-"):
        items.append(f"review.md must start with a '{REVIEW_LINE} ...' line naming what "
                     "waits on the user (sending questions, sharing the sheet, a load)")


def is_spec(doc):
    return isinstance(doc, dict) and any(k in doc for k in ("openapi", "swagger", "$schema"))


def find_samples(out):
    found = []
    folder = os.path.join(out, "inputs")
    if not os.path.isdir(folder):
        return found
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".json"):
            continue
        path = os.path.join(folder, name)
        try:
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
        except (ValueError, OSError):
            continue
        if not is_spec(doc):
            found.append(path)
    return found


def sample_strings(value, path=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from sample_strings(v, f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        for v in value:
            yield from sample_strings(v, path + "[]")
    elif isinstance(value, str):
        yield path, value
        for line in value.splitlines():
            if line.strip() != value:
                yield path, line.strip()


def allowed_values(data):
    allowed = set()
    for f in data.get("reference/source_fields.csv", []):
        allowed.update(split_list(f.get("enum", ""), "|"))
        if f.get("example"):
            allowed.add(f["example"])
    return allowed


def spec_text(data):
    """Lowercased text of the spec's own paths and descriptions.

    A value the customer's spec already prints (a field path, a word used in a
    description, a canned response message) is not personal data.
    """
    parts = []
    for f in data.get("reference/source_fields.csv", []):
        parts += [f.get("path", ""), f.get("description", ""), f.get("example", "")]
    return "\n".join(parts).lower()


def bounded(value):
    """Match a value only when it is not part of a longer word or number."""
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(value)}(?![A-Za-z0-9])")


def in_spec(value, text):
    return re.search(rf"(?<![a-z0-9]){re.escape(value.lower())}(?![a-z0-9])", text) is not None


def output_files(out):
    for root, dirs, files in os.walk(out):
        rel = os.path.relpath(root, out)
        if rel == "inputs" or rel.startswith("inputs" + os.sep):
            continue
        for name in files:
            if rel == "." and name == "checks.md":
                continue
            yield os.path.join(root, name)


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (UnicodeDecodeError, OSError):
        return None


def check_values_leak(out, data, samples, rep, title="Sample values in outputs"):
    items = rep.section(title)
    allowed = allowed_values(data)
    spec = spec_text(data)
    needles = []
    for s in samples:
        try:
            with open(s, encoding="utf-8") as f:
                doc = json.load(f)
        except OSError as e:
            items.append(f"sample {s} cannot be read: {e.strerror}")
            continue
        except (UnicodeDecodeError, ValueError):
            items.append(f"sample {s} is not UTF-8 JSON")
            continue
        for path, value in sample_strings(doc):
            if len(value) < MIN_VALUE_LEN or value in allowed or in_spec(value, spec):
                continue
            needles.append((os.path.basename(s), path, value))
    patterns = [(s, p, bounded(v)) for s, p, v in needles]
    for f in output_files(out):
        text = read_text(f)
        if text is None:
            continue
        rel = os.path.relpath(f, out)
        hit_paths = sorted({f"{s}:{p}" for s, p, rx in patterns if rx.search(text)})
        for hp in hit_paths:
            items.append(f"{rel} holds a value from sample {hp}; describe it by shape")


def check_dashes(out, rep):
    items = rep.section("Dashes")
    for f in output_files(out):
        text = read_text(f)
        if text is None:
            continue
        for n, line in enumerate(text.splitlines(), start=1):
            if any(d in line for d in DASHES):
                items.append(f"{os.path.relpath(f, out)}:{n} has an em-dash or en-dash")


CHECKLIST_D = [f"D{i}" for i in range(1, 12)]
GRAIN_LINES = ["Row type", "Claim key", "Exposure key", "Document rule", "Id rule",
               "Re-send rule"]
RECON_LINES = ["Rows read", "Rows skipped", "Claims", "Exposures"]
# Amounts written with a decimal point and whole numbers of up to 4 digits (years,
# counts) are skipped. Every other number is searched, including 5 and 6 digit values
# (postal codes, short claim ids, spreadsheet serial dates). Allowed false positives:
# a 5 or 6 digit whole amount or a serial date that an output repeats exactly.
NUMBER = re.compile(r"^-?[1-9]\d{0,3}$|^-?\d{1,9}\.\d{1,4}$|^0$")


def labelled_lines(text):
    return {k.strip(): v.strip() for k, v in re.findall(r"(?m)^\s*-\s*([^:\n]+):[ \t]*(.*)$", text)}


def source_types(data):
    return {f["path"]: f.get("type", "").strip().lower()
            for f in data.get("reference/source_fields.csv", [])}


def check_bulk(out, data, rep):
    items = rep.section("Bulk grain and reconciliation")
    for name, labels in (("grain.md", GRAIN_LINES), ("reconciliation.md", RECON_LINES)):
        path = os.path.join(out, name)
        if not os.path.exists(path):
            items.append(f"{name} is missing")
            continue
        with open(path, encoding="utf-8") as f:
            text = f.read()
        found = labelled_lines(text)
        for label in labels:
            if not found.get(label):
                items.append(f"{name} has no '- {label}:' line")
        if name == "reconciliation.md":
            for path_, typ in source_types(data).items():
                if typ == "money" and path_ not in text:
                    items.append(f"reconciliation.md has no line for money column {path_}")

    items = rep.section("Bulk columns")
    types = source_types(data)
    dates = [p for p, t in types.items() if t == "date"]
    for i, r in enumerate(data.get("mapping.csv", []), start=2):
        if types.get(r.get("source_path")) != "money":
            continue
        text = r.get("transform", "")
        if not any(re.search(rf"(?<![\w.]){re.escape(d)}(?![\w])", text) for d in dates):
            items.append(f"mapping.csv row {i} ({r['source_path']}): money row names no "
                         "original date column in transform")
    rules = data.get("validation_rules.csv", [])
    for d in dates:
        if not any(r.get("source_path") == d and r.get("kind") == "date" for r in rules):
            items.append(f"date column {d} has no date format rule in validation_rules.csv")
    xwalk = {r.get("source_path") for r in data.get("code_crosswalk.csv", [])}
    for f in data.get("reference/source_fields.csv", []):
        is_code = f.get("type", "").strip().lower() == "code" or f.get("format", "").startswith(
            "code list")
        if is_code and f["path"] not in xwalk:
            items.append(f"code column {f['path']} has no crosswalk rows")


def data_values(path):
    """Yield (column, value) for every cell of a CSV or XLSX data file."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import inventory
    header, rows = inventory.read_table(path)
    for r in rows:
        for col, v in zip(header, r):
            yield col, v.strip()


def check_data_leak(out, data, data_files, rep):
    items = rep.section("Data values in outputs")
    allowed = allowed_values(data)
    spec = spec_text(data)
    needles = {}
    for path in data_files:
        try:
            cells = list(data_values(path))
        except OSError as e:
            items.append(f"data file {path} cannot be read: {e.strerror}")
            continue
        except Exception as e:  # inventory.InputError and friends: report, do not crash
            items.append(f"data file {path} cannot be read: {str(e).splitlines()[0]}")
            continue
        for col, v in cells:
            if len(v) < MIN_VALUE_LEN or v in allowed or NUMBER.match(v) or in_spec(v, spec):
                continue
            needles.setdefault(v, (os.path.basename(path), col))
    patterns = [(bounded(v), src) for v, src in needles.items()]
    for f in output_files(out):
        text = read_text(f)
        if text is None:
            continue
        rel = os.path.relpath(f, out)
        hits = sorted({f"{s}:{c}" for rx, (s, c) in patterns if rx.search(text)})
        for h in hits:
            items.append(f"{rel} holds a value from data file column {h}; describe it by shape")


def header_of(path):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import inventory
    layout = inventory.read_layout(path)
    if layout is not None:
        return list(layout)
    return inventory.read_table(path)[0]


def layout_drift(pinned, new):
    """Return problem lines for added, removed, renamed and moved columns."""
    problems = []
    added = [c for c in new if c not in pinned]
    removed = [c for c in pinned if c not in new]
    for c in list(removed):
        pos = pinned.index(c)
        if pos < len(new) and new[pos] in added:
            problems.append(f"column {c} renamed to {new[pos]} at position {pos + 1}")
            added.remove(new[pos])
            removed.remove(c)
    problems += [f"column {c} removed" for c in removed]
    problems += [f"column {c} added at position {new.index(c) + 1}" for c in added]
    common_old = [c for c in pinned if c in new]
    common_new = [c for c in new if c in pinned]
    for c in common_old:
        if common_old.index(c) != common_new.index(c):
            problems.append(f"column {c} moved from position {pinned.index(c) + 1} to "
                            f"{new.index(c) + 1}")
    return problems


def run(out, samples=None, mode="fnol", data_files=None, layout=None, header=None,
        before_review=False):
    rep = Report(final=not before_review)
    data = check_files(out, rep, before_review)
    check_coverage(data, rep)
    check_values(data, rep)
    check_targets(data, rep)
    check_crosswalks(data, rep)
    check_rules_and_tests(data, rep)
    wanted = CHECKLIST_B + (CHECKLIST_D if mode == "bulk" else [])
    check_touchpoints(data, rep, wanted)
    check_questions(data, rep)
    if not before_review:
        check_review(data, rep)
    check_values_leak(out, data, samples if samples is not None else find_samples(out), rep)
    if mode == "bulk":
        check_bulk(out, data, rep)
        check_data_leak(out, data, data_files or [], rep)
    if layout and header:
        drift = rep.section("Layout drift")
        try:
            drift.extend(layout_drift(header_of(layout), header_of(header)))
        except OSError as e:
            drift.append(f"cannot read {e.filename}: {e.strerror}")
    check_dashes(out, rep)
    return rep


def status(out):
    """Return (ok, message) for the run's checks.md: ok only for a final run with 0 problems."""
    path = os.path.join(out, "checks.md")
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return False, "no checks.md: run check_mapping.py <out> (final mode)"
    if not lines or lines[0] != MODE_FINAL:
        return False, "checks.md is not from a final run: run check_mapping.py <out> without --before-review"
    if "Problems: 0" not in lines:
        return False, "checks.md (final) shows problems: fix them and run again"
    return True, "checks.md is final with 0 problems"


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out")
    parser.add_argument("--sample", action="append", default=None)
    parser.add_argument("--mode", choices=["fnol", "bulk"], default="fnol")
    parser.add_argument("--data", action="append", default=None)
    parser.add_argument("--layout")
    parser.add_argument("--header")
    parser.add_argument("--before-review", action="store_true",
                        help="step 13: review.md is not written yet")
    parser.add_argument("--status", action="store_true",
                        help="only read checks.md: exit 0 when it is final with 0 problems")
    args = parser.parse_args(argv)
    if args.status:
        ok, message = status(args.out)
        print(message, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1
    if not os.path.isdir(args.out):
        print(f"{args.out} is not a folder", file=sys.stderr)
        return 2
    if bool(args.layout) != bool(args.header):
        print("--layout and --header go together", file=sys.stderr)
        return 2
    rep = run(args.out, args.sample, args.mode, args.data, args.layout, args.header,
              args.before_review)
    try:
        with open(os.path.join(args.out, "checks.md"), "w", encoding="utf-8") as f:
            f.write(rep.markdown())
    except OSError as e:
        print(f"cannot write checks.md: {e.strerror}", file=sys.stderr)
        return 2
    print(f"{rep.problems} problems; see {os.path.join(args.out, 'checks.md')}")
    return 1 if rep.problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
