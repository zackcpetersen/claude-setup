import csv
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import inventory  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures")
SPEC = os.path.join(FIXTURES, "northwind_openapi.json")
SAMPLE = os.path.join(FIXTURES, "northwind_sample.json")


def rows_by_path(path):
    with open(path, newline="", encoding="utf-8") as f:
        return {r["path"]: r for r in csv.DictReader(f)}


class InventoryOnNorthwind(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = os.path.join(cls.tmp.name, "reference", "source_fields.csv")
        cls.code = inventory.main([SPEC, cls.out])
        cls.rows = rows_by_path(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_writes_every_path(self):
        self.assertEqual(self.code, 0)
        self.assertEqual(len(self.rows), 137)

    def test_columns(self):
        with open(self.out, newline="", encoding="utf-8") as f:
            self.assertEqual(next(csv.reader(f)), inventory.COLUMNS)

    def test_ref_resolved(self):
        self.assertIn("driver.phones.mobile.number", self.rows)
        self.assertIn("lossLocation.postalCode", self.rows)

    def test_allof_merged(self):
        self.assertIn("driver.licenseNumber", self.rows)
        self.assertIn("driver.firstName", self.rows)

    def test_arrays(self):
        self.assertEqual(self.rows["policeReport.responders"]["type"], "array")
        self.assertIn("policeReport.responders[].badgeNumber", self.rows)
        self.assertIn("otherParties[].insurer.contactPhone", self.rows)

    def test_array_of_codes_keeps_enum(self):
        self.assertIn("REAR", self.rows["vehicle.damageAreas"]["enum"].split("|"))

    def test_required(self):
        self.assertEqual(self.rows["lossTime"]["required"], "Yes")
        self.assertEqual(self.rows["policyNumber"]["required"], "No")
        self.assertEqual(self.rows["vehicle.vin"]["required"], "Yes")

    def test_pattern_enum_example(self):
        self.assertEqual(self.rows["lossTime"]["pattern"], "[0-2][0-9]:[0-5][0-9]")
        self.assertEqual(self.rows["driver.gender"]["enum"], "M|F|X|U")
        self.assertEqual(self.rows["policyNumber"]["example"], "NWC-AUTO-00123")
        self.assertEqual(self.rows["lossDescription"]["max_length"], "2000")

    def test_response_bodies_included(self):
        self.assertIn("fieldErrors[].reason", self.rows)


class InventoryOnSample(unittest.TestCase):
    def test_sample_paths_are_in_the_spec(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec_out = os.path.join(tmp, "reference", "spec.csv")
            sample_out = os.path.join(tmp, "reference", "sample.csv")
            inventory.main([SPEC, spec_out])
            self.assertEqual(inventory.main([SAMPLE, sample_out]), 0)
            sample = rows_by_path(sample_out)
            self.assertIn("policeReport.responders[].officerName", sample)
            self.assertNotIn("policeReport.responders[]", sample)
            self.assertEqual(set(sample) - set(rows_by_path(spec_out)), set())

    def test_sample_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "reference", "s.csv")
            inventory.main([SAMPLE, out])
            rows = rows_by_path(out)
            self.assertEqual(rows["testClaim"]["type"], "boolean")
            self.assertEqual(rows["vehicle.year"]["type"], "integer")


class InventoryYaml(unittest.TestCase):
    def test_yaml_without_pyyaml_prints_the_uv_line(self):
        saved = inventory.yaml
        inventory.yaml = None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                spec = os.path.join(tmp, "spec.yaml")
                with open(spec, "w") as f:
                    f.write("openapi: 3.0.3\n")
                err = io.StringIO()
                with redirect_stderr(err):
                    code = inventory.main([spec, os.path.join(tmp, "reference", "out.csv")])
                self.assertEqual(code, 2)
                self.assertIn("uv run --no-project --with pyyaml python -I", err.getvalue())
                self.assertFalse(os.path.exists(os.path.join(tmp, "reference", "out.csv")))
        finally:
            inventory.yaml = saved

    @unittest.skipIf(inventory.yaml is None, "PyYAML not installed")
    def test_yaml_with_pyyaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = os.path.join(tmp, "spec.yaml")
            with open(SPEC) as f:
                doc = json.load(f)
            with open(spec, "w") as f:
                inventory.yaml.safe_dump(doc, f)
            out = os.path.join(tmp, "reference", "out.csv")
            self.assertEqual(inventory.main([spec, out]), 0)
            self.assertEqual(len(rows_by_path(out)), 137)


class InventoryJsonSchema(unittest.TestCase):
    def test_plain_json_schema(self):
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "required": ["id"],
            "properties": {
                "id": {"type": "string"},
                "items": {"type": "array", "items": {"$ref": "#/$defs/Item"}},
            },
            "$defs": {"Item": {"type": "object", "properties": {"sku": {"type": "string"}}}},
        }
        with tempfile.TemporaryDirectory() as tmp:
            spec = os.path.join(tmp, "s.json")
            with open(spec, "w") as f:
                json.dump(schema, f)
            out = os.path.join(tmp, "reference", "o.csv")
            self.assertEqual(inventory.main([spec, out]), 0)
            rows = rows_by_path(out)
            self.assertEqual(set(rows), {"id", "items", "items[].sku"})
            self.assertEqual(rows["id"]["required"], "Yes")


if __name__ == "__main__":
    unittest.main()
