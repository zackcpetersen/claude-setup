"""Bad input and output guards: each ends with one clean line and a non-zero exit."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import check_mapping  # noqa: E402
import inventory  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures")
SPEC = os.path.join(FIXTURES, "northwind_openapi.json")


def run_inventory(args):
    err = io.StringIO()
    with redirect_stderr(err):
        code = inventory.main(args)
    return code, err.getvalue()


class InventoryErrors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ref = os.path.join(self.tmp.name, "run", "reference")

    def tearDown(self):
        self.tmp.cleanup()

    def assert_clean_failure(self, args, fragment):
        code, err = run_inventory(args)
        self.assertEqual(code, 2, err)
        self.assertIn(fragment, err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)

    def test_missing_spec(self):
        self.assert_clean_failure([os.path.join(self.tmp.name, "nope.json"),
                                   os.path.join(self.ref, "s.csv")], "cannot read")

    def test_missing_profile_input(self):
        self.assert_clean_failure(["--profile", os.path.join(self.tmp.name, "nope.csv"),
                                   os.path.join(self.ref, "p.csv")], "cannot read")

    def test_no_request_or_response_body(self):
        spec = os.path.join(self.tmp.name, "empty.json")
        with open(spec, "w") as f:
            json.dump({"openapi": "3.0.3", "paths": {"/x": {"get": {"responses": {}}}}}, f)
        self.assert_clean_failure([spec, os.path.join(self.ref, "s.csv")],
                                  "no request or response body")

    def test_spec_not_utf8(self):
        spec = os.path.join(self.tmp.name, "spec.json")
        with open(spec, "wb") as f:
            f.write('{"note": "café"}'.encode("cp1252"))
        self.assert_clean_failure([spec, os.path.join(self.ref, "s.csv")], "is not UTF-8")

    def test_output_cannot_be_written(self):
        os.makedirs(os.path.join(self.ref, "s.csv"))  # a folder where the file should go
        self.assert_clean_failure([SPEC, os.path.join(self.ref, "s.csv")], "cannot write")

    def test_output_outside_reference_folder(self):
        self.assert_clean_failure([SPEC, os.path.join(self.tmp.name, "s.csv")],
                                  "outputs go in <run folder>/reference/")

    def test_output_equal_to_input(self):
        os.makedirs(self.ref)
        layout = os.path.join(self.ref, "layout.csv")
        with open(layout, "w") as f:
            f.write("column_name,type\na,text\n")
        self.assert_clean_failure(["--tabular", layout, layout], "it is also an input file")
        with open(layout) as f:
            self.assertIn("column_name", f.read())

    @unittest.skipIf(shutil.which("git") is None, "git not installed")
    def test_output_inside_git_repo(self):
        repo = os.path.join(self.tmp.name, "repo")
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q", repo], check=True)
        self.assert_clean_failure([SPEC, os.path.join(repo, "run", "reference", "s.csv")],
                                  "inside a git repo")


class Encodings(unittest.TestCase):
    """Old claims systems often export CSV in a Windows encoding."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = os.path.join(self.tmp.name, "claims.csv")
        with open(self.data, "wb") as f:
            f.write("claim_number,notes\nCLM0001,Café owner reported\n".encode("cp1252"))
        self.ref = os.path.join(self.tmp.name, "run", "reference")

    def tearDown(self):
        self.tmp.cleanup()

    def test_profile_falls_back_and_says_so(self):
        code, err = run_inventory(["--profile", self.data, os.path.join(self.ref, "p.csv")])
        self.assertEqual(code, 0, err)
        self.assertIn("read it as cp1252", err)

    def test_tabular_falls_back(self):
        code, err = run_inventory(["--tabular", self.data, os.path.join(self.ref, "t.csv")])
        self.assertEqual(code, 0, err)
        self.assertIn("cp1252", err)

    def test_check_mapping_data_falls_back(self):
        err = io.StringIO()
        with redirect_stderr(err):
            cells = list(check_mapping.data_values(self.data))
        self.assertIn(("notes", "Café owner reported"), cells)
        self.assertIn("cp1252", err.getvalue())


class DataScan(unittest.TestCase):
    """--data on a copy of the good run, with a made-up data file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "run")
        shutil.copytree(os.path.join(FIXTURES, "good_run"), self.out)
        self.data = os.path.join(self.tmp.name, "data.csv")
        with open(self.data, "w") as f:
            f.write("postal_code,claim_id,year,amount\n02139,481516,2021,12.50\n")

    def tearDown(self):
        self.tmp.cleanup()

    def problems(self, data_files):
        rep = check_mapping.run(self.out, [], "bulk", data_files)
        return [i for title, items in rep.sections if title == "Data values in outputs"
                for i in items]

    def append_to_questions(self, text):
        with open(os.path.join(self.out, "questions.md"), "a") as f:
            f.write(text)

    def test_five_and_six_digit_values_are_scanned(self):
        self.append_to_questions("\nSeen: 02139 and 481516.\n")
        found = self.problems([self.data])
        self.assertEqual(len(found), 2, found)
        self.assertTrue(any("data.csv:postal_code" in p for p in found))
        self.assertTrue(any("data.csv:claim_id" in p for p in found))

    def test_years_and_amounts_are_not_flagged(self):
        self.append_to_questions("\nLosses from 2021, sums like 12.50.\n")
        self.assertEqual(self.problems([self.data]), [])

    def test_missing_data_file(self):
        found = self.problems([os.path.join(self.tmp.name, "nope.csv")])
        self.assertEqual(len(found), 1, found)
        self.assertIn("cannot be read", found[0])


if __name__ == "__main__":
    unittest.main()
