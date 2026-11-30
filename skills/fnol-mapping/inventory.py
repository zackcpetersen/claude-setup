"""Turn a customer spec or sample payload into a flat list of source fields.

Usage:
  python3 inventory.py <spec or sample> <out.csv>
  python3 inventory.py --tabular <layout or header file> <out.csv> [--codes <codes.csv>]
  python3 inventory.py --profile <data file> <profile.csv> [--layout <layout.csv>] [--codes <codes.csv>]

Input is one of:
  - an OpenAPI file (JSON, or YAML with PyYAML): every request and response body
    schema is walked (responses matter for the error contract)
  - a JSON Schema file: the root schema is walked
  - a sample payload (JSON): paths and types are read from the values

Output columns: path, root, type, required, pattern, enum, max_length, format,
example, description. Arrays are written as `name[]`. Local `$ref`s are resolved
and `allOf` is merged. Paths start below the request body; the `root` column names
the body schema. When two request bodies share a path, the later one is written as
`<root>:<path>`.

Bulk mode (rollovers and bulk loads):
  --tabular reads a layout (a CSV or XLSX with a `column_name` column, plus optional
  `type`, `description`, `required`, `max_length` and `code_list` columns) or a bare
  header row, and writes one path per column. With --codes (columns `code_list`,
  `code`, `label`), each code column's allowed codes go in the `enum` column.
  --profile reads a data file (CSV, or XLSX with openpyxl) and writes counts and
  shapes per column: rows, filled, fill rate, distinct count, min and max length, inferred
  type, date formats seen, values with a leading zero. It never writes a value from
  the file, with one exception: with --layout and --codes, for each code column it
  writes how many values are outside the declared list, and lists those codes only
  when a code is 6 characters or fewer and appears on 5 or more rows.

Outputs: every output path must sit in a folder named `reference` (the run's
`<run folder>/reference/`), outside any git repo, and must not be an input file.
A CSV that is not UTF-8 is read as cp1252, then latin-1, with a note on stderr
(old claims systems often export in Windows encodings).

Exit codes: 0 done, 2 bad input or a missing optional library (the message says
which command to run instead).
"""
import csv
import json
import os
import re
import subprocess
import sys

try:
    import yaml
except ImportError:  # optional
    yaml = None

COLUMNS = ["path", "root", "type", "required", "pattern", "enum", "max_length",
           "format", "example", "description"]

UV_YAML = ("PyYAML is not installed. Run instead:\n"
           "  uv run --no-project --with pyyaml python -I {script} {args}")
UV_XLSX = ("openpyxl is not installed. Run instead:\n"
           "  uv run --no-project --with openpyxl python -I {script} {args}")
PROFILE_COLUMNS = ["column", "rows", "filled", "fill_rate", "distinct", "min_length", "max_length",
                   "inferred_type", "date_formats", "leading_zero", "out_of_list_count",
                   "out_of_list_codes"]
CODE_MAX_LEN = 6
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
CODE_MIN_ROWS = 5


class InputError(Exception):
    pass


def load(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    except UnicodeDecodeError:
        raise InputError(f"{path} is not UTF-8; save the spec as UTF-8 and run again")
    if path.lower().endswith((".yaml", ".yml")):
        if yaml is None:
            raise InputError(UV_YAML.format(script=os.path.abspath(__file__),
                                            args=" ".join(sys.argv[1:]) or "<spec> <out.csv>"))
        try:
            return yaml.safe_load(text)
        except yaml.YAMLError as e:
            raise InputError(f"{path} is not valid YAML: {str(e).splitlines()[0]}")
    try:
        return json.loads(text)
    except ValueError as e:
        raise InputError(f"{path} is not valid JSON: {e}")


def kind_of(doc):
    if isinstance(doc, dict) and ("openapi" in doc or "swagger" in doc):
        return "openapi"
    if isinstance(doc, dict) and ("$schema" in doc or doc.get("type") == "object"
                                  and "properties" in doc):
        return "jsonschema"
    return "sample"


class Walker:
    def __init__(self, doc):
        self.doc = doc
        self.rows = {}

    def resolve(self, schema, seen):
        """Follow local $refs and merge allOf. Returns (schema, seen)."""
        while isinstance(schema, dict) and "$ref" in schema:
            ref = schema["$ref"]
            if not ref.startswith("#/"):
                raise InputError(f"only local $refs are supported, got {ref}")
            if ref in seen:
                return {"type": "object", "description": f"(recursive {ref})"}, seen
            seen = seen | {ref}
            node = self.doc
            for part in ref[2:].split("/"):
                node = node[part.replace("~1", "/").replace("~0", "~")]
            schema = node
        if isinstance(schema, dict) and "allOf" in schema:
            merged = {k: v for k, v in schema.items() if k != "allOf"}
            props = dict(merged.get("properties", {}))
            required = list(merged.get("required", []))
            for part in schema["allOf"]:
                sub, seen = self.resolve(part, seen)
                props.update(sub.get("properties", {}))
                required += sub.get("required", [])
                for k, v in sub.items():
                    if k not in ("properties", "required"):
                        merged.setdefault(k, v)
            merged["properties"] = props
            merged["required"] = required
            if "type" not in merged and props:
                merged["type"] = "object"
            schema = merged
        return schema, seen

    def add(self, path, root, schema, required):
        if path in self.rows and self.rows[path]["root"] != root:
            path = f"{root}:{path}"
        enum = schema.get("enum") or []
        example = schema.get("example", "")
        if isinstance(example, (dict, list)):
            example = json.dumps(example)
        typ = schema.get("type", "")
        if not typ:
            typ = "object" if "properties" in schema else ("array" if "items" in schema else "")
        self.rows[path] = {
            "path": path,
            "root": root,
            "type": typ,
            "required": "Yes" if required else "No",
            "pattern": schema.get("pattern", ""),
            "enum": "|".join(str(v) for v in enum),
            "max_length": schema.get("maxLength", ""),
            "format": schema.get("format", ""),
            "example": example,
            "description": " ".join(str(schema.get("description", "")).split()),
        }
        return path

    def walk(self, schema, prefix, root, required, seen=frozenset()):
        schema, seen = self.resolve(schema, seen)
        if not isinstance(schema, dict):
            return
        key = self.add(prefix, root, schema, required) if prefix else prefix
        if "properties" in schema or schema.get("type") == "object":
            req = set(schema.get("required", []))
            for name, sub in schema.get("properties", {}).items():
                path = f"{prefix}.{name}" if prefix else name
                self.walk(sub, path, root, name in req, seen)
        if "items" in schema:
            items, seen2 = self.resolve(schema["items"], seen)
            if isinstance(items, dict) and ("properties" in items or "allOf" in items):
                self.walk_children(items, prefix + "[]", root, seen2)
            elif key:
                self.rows[key]["type"] = "array"
                if items.get("enum"):
                    self.rows[key]["enum"] = "|".join(str(v) for v in items["enum"])
                if items.get("pattern"):
                    self.rows[key]["pattern"] = items["pattern"]

    def walk_children(self, schema, prefix, root, seen):
        req = set(schema.get("required", []))
        for name, sub in schema.get("properties", {}).items():
            self.walk(sub, f"{prefix}.{name}", root, name in req, seen)

    def walk_sample(self, value, prefix):
        if isinstance(value, dict):
            if prefix and prefix not in self.rows:
                self.rows[prefix] = blank_row(prefix, "object")
            for k, v in value.items():
                self.walk_sample(v, f"{prefix}.{k}" if prefix else k)
        elif isinstance(value, list):
            if prefix and prefix not in self.rows:
                self.rows[prefix] = blank_row(prefix, "array")
            for item in value:
                if isinstance(item, dict):
                    for k, v in item.items():
                        self.walk_sample(v, f"{prefix}[].{k}")
                elif isinstance(item, list):
                    self.walk_sample(item, prefix + "[]")
        else:
            if prefix not in self.rows:
                self.rows[prefix] = blank_row(prefix, json_type(value))


def json_type(v):
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "number"
    if v is None:
        return "null"
    return "string"


def blank_row(path, typ):
    row = {c: "" for c in COLUMNS}
    row.update(path=path, root="sample", type=typ)
    return row


def request_roots(doc):
    roots = []
    for path_item in (doc.get("paths") or {}).values():
        for op in path_item.values():
            if not isinstance(op, dict):
                continue
            bodies = [op.get("requestBody") or {}]
            bodies += [r for r in (op.get("responses") or {}).values() if isinstance(r, dict)]
            for body in bodies:
                for media in (body.get("content") or {}).values():
                    schema = media.get("schema")
                    if schema is None:
                        continue
                    name = schema.get("$ref", "").rsplit("/", 1)[-1] or op.get("operationId", "body")
                    if name not in [n for n, _ in roots]:
                        roots.append((name, schema))
    return roots


def inventory(doc):
    w = Walker(doc)
    kind = kind_of(doc)
    if kind == "openapi":
        roots = request_roots(doc)
        if not roots:
            raise InputError("no request or response body schema found under paths")
        for name, schema in roots:
            w.walk(schema, "", name, True)
    elif kind == "jsonschema":
        w.walk(doc, "", doc.get("title", "root"), True)
    else:
        if isinstance(doc, list):
            for item in doc:
                w.walk_sample(item, "")
        else:
            w.walk_sample(doc, "")
    return list(w.rows.values())


def check_output(out, inputs):
    """Refuse an output path outside a run's `reference/` folder, inside a git
    work tree, or equal to an input file."""
    out_abs = os.path.realpath(out)
    for src in inputs:
        if src and os.path.realpath(src) == out_abs:
            raise InputError(f"refusing to write {out}: it is also an input file")
    folder = os.path.dirname(out_abs)
    if os.path.basename(folder) != "reference":
        raise InputError(f"refusing to write {out}: outputs go in <run folder>/reference/")
    probe = folder
    while not os.path.isdir(probe) and os.path.dirname(probe) != probe:
        probe = os.path.dirname(probe)
    try:
        inside = subprocess.run(["git", "-C", probe, "rev-parse", "--is-inside-work-tree"],
                                capture_output=True, text=True).stdout.strip() == "true"
    except OSError:
        inside = False
    if inside:
        raise InputError(f"refusing to write {out}: the run folder is inside a git repo")


def write_csv(rows, out, columns):
    try:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
    except OSError as e:
        raise InputError(f"cannot write {out}: {e.strerror or e}")


def write(rows, out):
    write_csv(rows, out, COLUMNS)


def read_table(path):
    """Return (header, rows as lists of strings) from a CSV or the first XLSX sheet."""
    if path.lower().endswith((".xlsx", ".xlsm")):
        try:
            import openpyxl
        except ImportError:
            raise InputError(UV_XLSX.format(script=os.path.abspath(__file__),
                                            args=" ".join(sys.argv[1:]) or "<args>"))
        if not os.path.exists(path):
            raise InputError(f"{path} does not exist")
        sheet = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
        table = [["" if v is None else str(v) for v in row]
                 for row in sheet.iter_rows(values_only=True)]
    else:
        table = None
        for encoding in ENCODINGS:
            try:
                with open(path, newline="", encoding=encoding) as f:
                    table = list(csv.reader(f))
            except UnicodeDecodeError:
                continue
            if encoding != ENCODINGS[0]:
                print(f"note: {path} is not UTF-8; read it as {encoding}", file=sys.stderr)
            break
    if not table:
        raise InputError(f"{path} is empty")
    header = [h.strip() for h in table[0]]
    return header, [r + [""] * (len(header) - len(r)) for r in table[1:]]


def read_codes(path):
    codes = {}
    if not path:
        return codes
    header, rows = read_table(path)
    for r in rows:
        rec = dict(zip(header, r))
        codes.setdefault(rec.get("code_list", "").strip(), []).append(rec.get("code", "").strip())
    return codes


def read_layout(path):
    """Return {column: layout row} when the file is a layout, else None."""
    header, rows = read_table(path)
    if "column_name" not in header:
        return None
    return {rec["column_name"].strip(): rec for rec in (dict(zip(header, r)) for r in rows)
            if rec.get("column_name", "").strip()}


def tabular(path, codes_path=None):
    codes = read_codes(codes_path)
    layout = read_layout(path)
    out = []
    if layout is None:
        header, _ = read_table(path)
        for name in header:
            row = blank_row(name, "")
            row["root"] = "file"
            out.append(row)
        return out
    for name, rec in layout.items():
        row = blank_row(name, rec.get("type", "").strip())
        row.update(root="file", required=rec.get("required", "").strip(),
                   max_length=rec.get("max_length", "").strip(),
                   description=" ".join(rec.get("description", "").split()))
        code_list = rec.get("code_list", "").strip()
        if code_list:
            row["format"] = f"code list {code_list}"
            row["enum"] = "|".join(codes.get(code_list, []))
        out.append(row)
    return out


DATE_SHAPES = [
    (re.compile(r"^\d{4}-\d{2}-\d{2}$"), "YYYY-MM-DD"),
    (re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}"), "YYYY-MM-DD time"),
    (re.compile(r"^\d{1,2}-[A-Za-z]{3}-\d{2,4}$"), "DD-Mon-YY"),
    (re.compile(r"^\d{8}$"), "YYYYMMDD or 8 digits"),
]
SLASH = re.compile(r"^(\d{1,2})[/.](\d{1,2})[/.](\d{2}|\d{4})$")
INT = re.compile(r"^-?\d+$")
DEC = re.compile(r"^-?\d*\.\d+$|^-?\d+\.\d*$")


def value_shape(v):
    """Classify one value. Returns (type, date format or '')."""
    m = SLASH.match(v)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), m.group(3)
        year = "YY" if len(y) == 2 else "YYYY"
        if a > 12 and b <= 12:
            return "date", f"DD/MM/{year}"
        if b > 12 and a <= 12:
            return "date", f"MM/DD/{year}"
        return "date", f"NN/NN/{year} (day or month first unknown)"
    for rx, name in DATE_SHAPES:
        if rx.match(v):
            if name.startswith("YYYYMMDD") and not ("19000101" <= v <= "21001231"):
                break
            return "date", name
    if INT.match(v):
        return "integer", ""
    if DEC.match(v):
        return "decimal", ""
    return "text", ""


def profile(path, layout_path=None, codes_path=None):
    header, rows = read_table(path)
    layout = read_layout(layout_path) if layout_path else None
    codes = read_codes(codes_path)
    out = []
    for i, name in enumerate(header):
        values = [r[i].strip() if i < len(r) else "" for r in rows]
        filled = [v for v in values if v]
        types, formats = {}, {}
        for v in filled:
            typ, fmt = value_shape(v)
            types[typ] = types.get(typ, 0) + 1
            if fmt:
                formats[fmt] = formats.get(fmt, 0) + 1
        declared = (layout or {}).get(name, {})
        if declared.get("type", "").strip().lower() == "date" and types.get("integer"):
            serial = sum(1 for v in filled if INT.match(v) and 1 <= len(v) <= 5)
            if serial:
                formats["spreadsheet serial number"] = serial
        if not types:
            inferred = "empty"
        elif len(types) == 1:
            inferred = next(iter(types))
        else:
            inferred = "mixed (" + ";".join(f"{k}:{n}" for k, n in sorted(types.items())) + ")"
        row = {
            "column": name,
            "rows": len(values),
            "filled": len(filled),
            "fill_rate": f"{len(filled) / len(values):.2f}" if values else "0.00",
            "distinct": len(set(filled)),
            "min_length": min((len(v) for v in filled), default=0),
            "max_length": max((len(v) for v in filled), default=0),
            "inferred_type": inferred,
            "date_formats": ";".join(f"{k}:{n}" for k, n in sorted(formats.items())),
            "leading_zero": sum(1 for v in filled if len(v) > 1 and v[0] == "0" and v.isdigit()),
            "out_of_list_count": "",
            "out_of_list_codes": "",
        }
        code_list = declared.get("code_list", "").strip()
        if code_list and code_list in codes:
            allowed = set(codes[code_list])
            outside = {}
            for v in filled:
                if v not in allowed:
                    outside[v] = outside.get(v, 0) + 1
            row["out_of_list_count"] = sum(outside.values())
            row["out_of_list_codes"] = "|".join(sorted(
                v for v, n in outside.items() if len(v) <= CODE_MAX_LEN and n >= CODE_MIN_ROWS))
        out.append(row)
    return out


def write_profile(rows, out):
    write_csv(rows, out, PROFILE_COLUMNS)


def option(argv, name):
    if name in argv:
        i = argv.index(name)
        if i + 1 >= len(argv):
            raise InputError(f"{name} needs a file")
        value = argv[i + 1]
        del argv[i:i + 2]
        return value
    return None


def main(argv):
    argv = list(argv)
    try:
        codes = option(argv, "--codes")
        layout = option(argv, "--layout")
        if argv[:1] == ["--tabular"] and len(argv) == 3:
            check_output(argv[2], [argv[1], codes])
            rows = tabular(argv[1], codes)
            write(rows, argv[2])
            print(f"{len(rows)} columns written to {argv[2]}")
            return 0
        if argv[:1] == ["--profile"] and len(argv) == 3:
            check_output(argv[2], [argv[1], codes, layout])
            rows = profile(argv[1], layout, codes)
            write_profile(rows, argv[2])
            print(f"{len(rows)} columns profiled to {argv[2]} (counts and shapes only)")
            return 0
        if len(argv) != 2 or argv[0].startswith("--"):
            print(__doc__, file=sys.stderr)
            return 2
        src, out = argv
        check_output(out, [src])
        rows = inventory(load(src))
        write(rows, out)
    except InputError as e:
        print(str(e), file=sys.stderr)
        return 2
    except OSError as e:
        print(f"cannot read {e.filename}: {e.strerror}", file=sys.stderr)
        return 2
    print(f"{len(rows)} paths written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
