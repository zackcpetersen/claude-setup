import csv
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import check_mapping  # noqa: E402
import inventory  # noqa: E402

ROLLOVER = os.path.join(HERE, "fixtures", "northwind_rollover")

LAYOUT = """column_name,type,description,code_list
claim_number,text,Claim number,
loss_date,date,Date of loss,
claim_status,code,Status,STATUS
cause_code,code,Cause of loss,CAUSE
paid_amount,money,Paid on this row,
txn_date,date,Transaction date,
claimant_name,text,Claimant,
"""
CODES = """code_list,code,label
STATUS,OPEN,Open
STATUS,CLOSED,Closed
"""
DATA = """claim_number,loss_date,claim_status,cause_code,paid_amount,txn_date,claimant_name
NWR00001,02/04/2023,OPEN,RE,500.00,02/06/2023,Claimant Placeholder 01
NWR00001,02/04/2023,OPEN,RE,125.00,03/01/2023,Claimant Placeholder 01
"""
TARGETS = """path,surface,type,allowed_values,evidence
external_id,public,string,,claim.schema.json:5
date_of_loss,public,string,,claim.schema.json:9
status,public,string,open|closed,claim.schema.json:12
loss_cause,public,string,,claim.schema.json:14
financial_transactions[].amount,public,number,,claim.schema.json:40
financial_transactions[].originated_at,public,string,,claim.schema.json:41
claim_parties[].name,public,string,,claim.schema.json:20
"""
MAPPING = [
    ("claim_number", "external_id", "Direct", "Copy; also the claim key", "No"),
    ("loss_date", "date_of_loss", "Transform", "Parse MM/DD/YYYY", "No"),
    ("claim_status", "status", "Transform", "crosswalk status", "No"),
    ("cause_code", "loss_cause", "Transform", "crosswalk cause", "No"),
    ("paid_amount", "financial_transactions[].amount", "Transform",
     "One payment per row, originated_at from txn_date", "No"),
    ("txn_date", "financial_transactions[].originated_at", "Transform", "Parse MM/DD/YYYY", "No"),
    ("claimant_name", "{party}.name", "Direct", "Copy", "Yes"),
]
RULES = [
    ("R1", "loss_date", "date", "A4;A7"), ("R2", "txn_date", "date", "A3"),
    ("R3", "claim_status", "enum", "A8"), ("R4", "claim_number", "pattern", "A1;A2"),
    ("R5", "claimant_name", "length", "A5"), ("R6", "(load)", "not_applicable", "A6;A9"),
]
GRAIN = """# Grain
- Row type: transaction
- Claim key: claim_number
- Exposure key: claim_number + cause_code
- Document rule: group rows by claim key
- Id rule: payment id = claim key + row position
- Re-send rule: patch when the claim key exists
"""
RECON = """# Reconciliation
- Rows read: 2
- Rows skipped: 0 (no totals row, none before the cutoff)
- Claims: 1
- Exposures: 1
- paid_amount: sum against the control total, positive is a payment, one currency
"""


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(text)


def write_csv(path, header, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    write(path, buf.getvalue())


class BulkRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self.out = os.path.join(base, "northwind-rollover-mapping")
        self.layout = os.path.join(base, "layout.csv")
        self.codes = os.path.join(base, "codes.csv")
        self.data = os.path.join(base, "data.csv")
        write(self.layout, LAYOUT)
        write(self.codes, CODES)
        write(self.data, DATA)
        inventory.write(inventory.tabular(self.layout, self.codes),
                        os.path.join(self.out, "reference", "source_fields.csv"))
        write(os.path.join(self.out, "reference", "targets.csv"), TARGETS)
        write_csv(os.path.join(self.out, "structural_rules.csv"),
                  ["source_block", "creates", "role", "record_id_rule", "links_to", "per_item",
                   "evidence"],
                  [["claimant_name", "party", "claimant", "claim key + position", "claim", "No",
                    "layout"]])
        write_csv(os.path.join(self.out, "mapping.csv"), check_mapping.MAPPING_COLUMNS,
                  [[src, "", tgt, "public", status, transform, "", "No", pd, "High",
                    "Yes" if pd == "Yes" else "No", "personal_data" if pd == "Yes" else "", "",
                    "", "claim.schema.json:1"]
                   for src, tgt, status, transform, pd in MAPPING])
        write_csv(os.path.join(self.out, "code_crosswalk.csv"),
                  ["code_list", "source_path", "source_value", "source_label", "target",
                   "target_value", "unknown_value_rule", "note"],
                  [["STATUS", "claim_status", "OPEN", "Open", "status", "open", "count and flag", ""],
                   ["STATUS", "claim_status", "CLOSED", "Closed", "status", "closed",
                    "count and flag", ""],
                   ["CAUSE", "cause_code", "RE", "Rear end", "loss_cause", "rear_end",
                    "count and flag", ""]])
        write_csv(os.path.join(self.out, "validation_rules.csv"),
                  ["rule_id", "source_path", "kind", "customer_rule", "our_rule", "checklist",
                   "on_failure", "evidence"],
                  [[rid, src, kind, "layout", "MM/DD/YYYY" if kind == "date" else "as stated",
                    chk, "hold row", "layout"] for rid, src, kind, chk in RULES])
        tests = []
        for rid, _, kind, _ in RULES:
            if kind != "not_applicable":
                tests += [[f"{rid}p", rid, "pass", "ok", "good shape", "loads"],
                          [f"{rid}f", rid, "fail", "bad", "bad shape", "held"]]
        tests.append(["F1", "", "flow", "load twice", "same file twice", "no duplicates"])
        write_csv(os.path.join(self.out, "test_cases.csv"),
                  ["case_id", "rule_ids", "kind", "proves", "input_shape", "expected"], tests)
        rows = [f"| B{i} item | needed | evidence |" for i in range(1, 11)]
        rows += [f"| D{i} item | needed | evidence |" for i in range(1, 12)]
        write(os.path.join(self.out, "touchpoints.md"),
              "| Item | Status | Evidence |\n|---|---|---|\n" + "\n".join(rows) + "\n")
        write(os.path.join(self.out, "questions.md"),
              "# Questions (drafts, not sent; sending needs a yes)\n\n"
              "## claims operations\n\n### Q1. Which status for OPEN rows?\n"
              "- Owner: claims operations\n- Default: open\n- Blocks go-live: No\n")
        write(os.path.join(self.out, "review.md"),
              "Waiting on your yes: start the import of data.csv\n\n# Engineer review\n")
        write(os.path.join(self.out, "grain.md"), GRAIN)
        write(os.path.join(self.out, "reconciliation.md"), RECON)

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, name, old, new):
        path = os.path.join(self.out, name)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn(old, text)
        write(path, text.replace(old, new))

    def problems(self, mode="bulk"):
        rep = check_mapping.run(self.out, [], mode, [self.data])
        return [i for _, items in rep.sections for i in items]

    def assert_one(self, fragment):
        found = self.problems()
        self.assertEqual(len(found), 1, found)
        self.assertIn(fragment, found[0])
        return found[0]


class GoodBulkRun(BulkRun):
    def test_no_problems(self):
        self.assertEqual(self.problems(), [])

    def test_main_bulk_exit_zero(self):
        self.assertEqual(check_mapping.main([self.out, "--mode", "bulk", "--data", self.data]), 0)

    def test_fnol_mode_does_not_need_d_rows(self):
        self.edit("touchpoints.md", "| D3 item | needed | evidence |\n", "")
        self.assertEqual(self.problems("fnol"), [])


class GrainAndReconciliation(BulkRun):
    def test_missing_grain_line(self):
        self.edit("grain.md", "- Id rule: payment id = claim key + row position\n", "")
        self.assert_one("grain.md has no '- Id rule:' line")

    def test_missing_grain_file(self):
        os.remove(os.path.join(self.out, "grain.md"))
        self.assert_one("grain.md is missing")

    def test_missing_reconciliation_line(self):
        self.edit("reconciliation.md", "- Rows skipped: 0 (no totals row, none before the cutoff)\n", "")
        self.assert_one("reconciliation.md has no '- Rows skipped:' line")

    def test_money_column_not_reconciled(self):
        self.edit("reconciliation.md", "- paid_amount:", "- paid:")
        self.assert_one("reconciliation.md has no line for money column paid_amount")

    def test_missing_d_row(self):
        self.edit("touchpoints.md", "| D3 item | needed | evidence |\n", "")
        self.assert_one("touchpoints.md has no row for D3")


class BulkColumns(BulkRun):
    def test_money_row_without_date_source(self):
        self.edit("mapping.csv", "originated_at from txn_date", "originated_at from the load date")
        self.assert_one("money row names no original date column")

    def test_date_column_without_format(self):
        self.edit("validation_rules.csv", "R1,loss_date,date", "R1,loss_date,pattern")
        self.assert_one("date column loss_date has no date format rule")

    def test_code_column_without_crosswalk(self):
        row = "CAUSE,cause_code,RE,Rear end,loss_cause,rear_end,count and flag,\n"
        self.edit("code_crosswalk.csv", row, "")
        self.assert_one("code column cause_code has no crosswalk rows")


class DataValues(BulkRun):
    def test_data_value_copied(self):
        self.edit("questions.md", "- Default: open", "- Default: open (seen for Claimant Placeholder 01)")
        problem = self.assert_one("questions.md holds a value from data file column data.csv:claimant_name")
        self.assertNotIn("Placeholder", problem)

    def test_codes_numbers_and_short_values_not_flagged(self):
        # OPEN is an allowed code, 500.00 a plain amount, RE a two-letter code.
        self.edit("questions.md", "- Default: open", "- Default: OPEN rows, 500.00 and RE")
        self.assertEqual(self.problems(), [])

    def test_long_digit_string_copied(self):
        write(self.data, DATA.replace("Claimant Placeholder 01\n", "Claimant Placeholder 01,5555550100\n")
              .replace("claimant_name\n", "claimant_name,claimant_phone\n"))
        self.edit("questions.md", "- Default: open", "- Default: open (call 5555550100)")
        found = self.problems()
        self.assertEqual(len(found), 1, found)
        self.assertIn("data.csv:claimant_phone", found[0])

    def test_claim_number_copied(self):
        self.edit("reconciliation.md", "- Claims: 1", "- Claims: 1 (NWR00001)")
        self.assert_one("data.csv:claim_number")


class LayoutDrift(unittest.TestCase):
    def test_rename_add_remove_move(self):
        found = check_mapping.layout_drift(["a", "b", "c", "d", "e"], ["a", "b2", "d", "c"])
        self.assertIn("column b renamed to b2 at position 2", found)
        self.assertIn("column e removed", found)
        self.assertTrue(any(p.startswith("column c moved") for p in found))
        self.assertEqual(check_mapping.layout_drift(["a", "b"], ["a", "b", "z"]),
                         ["column z added at position 3"])

    def test_no_drift(self):
        self.assertEqual(check_mapping.layout_drift(["a", "b"], ["a", "b"]), [])

    def test_fixture_month_two_renames_loss_date(self):
        found = check_mapping.layout_drift(
            check_mapping.header_of(os.path.join(ROLLOVER, "layout.csv")),
            check_mapping.header_of(os.path.join(ROLLOVER, "claims_2026_02.csv")))
        self.assertEqual(found, ["column loss_date renamed to date_of_loss at position 7"])

    def test_main_reports_drift(self):
        with tempfile.TemporaryDirectory() as out:
            rep = check_mapping.run(out, [], "fnol", None,
                                    os.path.join(ROLLOVER, "claims_2026_01.csv"),
                                    os.path.join(ROLLOVER, "claims_2026_02.csv"))
            drift = dict(rep.sections)["Layout drift"]
            self.assertEqual(drift, ["column loss_date renamed to date_of_loss at position 7"])


class Profile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_profile_writes_no_value(self):
        out = os.path.join(self.tmp.name, "reference", "profile.csv")
        code = inventory.main(["--profile", os.path.join(ROLLOVER, "claims_2026_01.csv"), out,
                               "--layout", os.path.join(ROLLOVER, "layout.csv"),
                               "--codes", os.path.join(ROLLOVER, "codes.csv")])
        self.assertEqual(code, 0)
        with open(out, encoding="utf-8") as f:
            text = f.read()
        header, rows = inventory.read_table(os.path.join(ROLLOVER, "claims_2026_01.csv"))
        values = {v.strip() for r in rows for v in r if len(v.strip()) >= 4}
        leaked = sorted(v for v in values if v in text and not v.replace(".", "").isdigit())
        self.assertEqual(leaked, [])
        self.assertEqual(text.count("\n"), len(header) + 1)

    def test_profile_shapes(self):
        rows = {r["column"]: r for r in inventory.profile(
            os.path.join(ROLLOVER, "claims_2026_01.csv"), os.path.join(ROLLOVER, "layout.csv"),
            os.path.join(ROLLOVER, "codes.csv"))}
        self.assertIn("DD/MM/YYYY", rows["loss_date"]["date_formats"])
        self.assertIn("MM/DD/YYYY", rows["loss_date"]["date_formats"])
        self.assertIn("spreadsheet serial number", rows["report_date"]["date_formats"])
        self.assertGreater(rows["policy_number"]["leading_zero"], 0)
        self.assertLess(rows["policy_number"]["min_length"], rows["policy_number"]["max_length"])
        self.assertEqual(rows["claim_status"]["out_of_list_count"], 2)
        self.assertEqual(rows["claim_status"]["out_of_list_codes"], "")
        self.assertLess(rows["claim_number"]["distinct"], rows["claim_number"]["rows"])

    def test_out_of_list_codes_only_short_and_frequent(self):
        data = os.path.join(self.tmp.name, "d.csv")
        layout = os.path.join(self.tmp.name, "l.csv")
        codes = os.path.join(self.tmp.name, "c.csv")
        vals = ["OK"] * 3 + ["ZZ"] * 5 + ["QQ"] * 2 + ["TOOLONGCODE"] * 6
        write(data, "status\n" + "\n".join(vals) + "\n")
        write(layout, "column_name,type,code_list\nstatus,code,ST\n")
        write(codes, "code_list,code,label\nST,OK,Fine\n")
        row = inventory.profile(data, layout, codes)[0]
        self.assertEqual(row["out_of_list_count"], 13)
        self.assertEqual(row["out_of_list_codes"], "ZZ")

    def test_xlsx_without_openpyxl_prints_the_uv_line(self):
        saved = sys.modules.get("openpyxl", "missing")
        sys.modules["openpyxl"] = None
        try:
            err = io.StringIO()
            with redirect_stderr(err):
                code = inventory.main(["--profile", os.path.join(self.tmp.name, "x.xlsx"),
                                       os.path.join(self.tmp.name, "reference", "p.csv")])
            self.assertEqual(code, 2)
            self.assertIn("uv run --no-project --with openpyxl python -I", err.getvalue())
        finally:
            if saved == "missing":
                del sys.modules["openpyxl"]
            else:
                sys.modules["openpyxl"] = saved


class Tabular(unittest.TestCase):
    def test_layout_with_codes(self):
        rows = {r["path"]: r for r in inventory.tabular(os.path.join(ROLLOVER, "layout.csv"),
                                                         os.path.join(ROLLOVER, "codes.csv"))}
        self.assertEqual(len(rows), 28)
        self.assertEqual(rows["claim_status"]["enum"], "O|C")
        self.assertEqual(rows["paid_amount"]["type"], "money")
        self.assertEqual(rows["loss_date"]["type"], "date")

    def test_bare_header(self):
        rows = inventory.tabular(os.path.join(ROLLOVER, "claims_2026_02.csv"))
        self.assertIn("date_of_loss", [r["path"] for r in rows])


if __name__ == "__main__":
    unittest.main()
