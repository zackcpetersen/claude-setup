import csv
import io
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import check_mapping  # noqa: E402

GOOD = os.path.join(HERE, "fixtures", "good_run")


class RunFolder(unittest.TestCase):
    """Each test copies the good run, breaks one thing, and expects one problem."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "northwind-mapping")
        shutil.copytree(GOOD, self.out)

    def tearDown(self):
        self.tmp.cleanup()

    def path(self, name):
        return os.path.join(self.out, name)

    def read_rows(self, name):
        with open(self.path(name), newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            return reader.fieldnames, list(reader)

    def write_rows(self, name, header, rows):
        with open(self.path(name), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=header)
            w.writeheader()
            w.writerows(rows)

    def edit_row(self, name, match_col, match_val, **changes):
        header, rows = self.read_rows(name)
        for r in rows:
            if r[match_col] == match_val:
                r.update(changes)
        self.write_rows(name, header, rows)

    def edit_text(self, name, old, new):
        with open(self.path(name), encoding="utf-8") as f:
            text = f.read()
        self.assertIn(old, text)
        with open(self.path(name), "w", encoding="utf-8") as f:
            f.write(text.replace(old, new))

    def problems(self):
        rep = check_mapping.run(self.out)
        return [item for _, items in rep.sections for item in items]

    def assert_one(self, fragment):
        found = self.problems()
        self.assertEqual(len(found), 1, found)
        self.assertIn(fragment, found[0])
        return found[0]


class GoodRun(RunFolder):
    def test_good_run_has_no_problems(self):
        self.assertEqual(self.problems(), [])

    def test_main_writes_checks_and_exits_zero(self):
        self.assertEqual(check_mapping.main([self.out]), 0)
        with open(self.path("checks.md")) as f:
            self.assertIn("Problems: 0", f.read())


class Coverage(RunFolder):
    def test_missing_row(self):
        header, rows = self.read_rows("mapping.csv")
        self.write_rows("mapping.csv", header, [r for r in rows if r["source_path"] != "lossTime"])
        self.assert_one("no mapping row for source path lossTime")

    def test_duplicate_row(self):
        header, rows = self.read_rows("mapping.csv")
        self.write_rows("mapping.csv", header, rows + [rows[0]])
        self.assert_one("duplicate row for policyNumber")

    def test_missing_output_file(self):
        os.remove(self.path("touchpoints.md"))
        self.assert_one("touchpoints.md is missing")

    def test_main_exits_one(self):
        os.remove(self.path("questions.md"))
        self.assertEqual(check_mapping.main([self.out]), 1)


class Values(RunFolder):
    def test_bad_status(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", mapping_status="Mapped")
        self.assert_one("mapping_status must be one of")

    def test_unflagged_service_only(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", target_surface="service_only")
        self.assert_one("review_flag must be Yes (target_surface service_only)")

    def test_unflagged_new_target(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", target_surface="new")
        self.assert_one("review_flag must be Yes (target_surface new)")

    def test_unflagged_low_confidence(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", confidence="Low")
        self.assert_one("review_flag must be Yes (Low confidence)")

    def test_unflagged_personal_data(self):
        self.edit_row("mapping.csv", "source_path", "driver.firstName", review_flag="No",
                      review_reason="")
        self.assert_one("review_flag must be Yes (personal data)")

    def test_unflagged_no_mapping(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", mapping_status="No mapping",
                      target="", target_surface="")
        self.assert_one("review_flag must be Yes (No mapping)")

    def test_question_without_owner_in_mapping(self):
        self.edit_row("mapping.csv", "source_path", "lossTime", owner="")
        self.assert_one("open_question has no owner")


class Targets(RunFolder):
    def test_unknown_target(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", target="policy_no")
        self.assert_one("target policy_no is not in targets.csv")

    def test_new_target_is_allowed(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", target="policy_no",
                      target_surface="new", review_flag="Yes", review_reason="new_target_needed")
        self.assertEqual(self.problems(), [])


class Crosswalks(RunFolder):
    def test_enum_value_without_crosswalk(self):
        header, rows = self.read_rows("code_crosswalk.csv")
        self.write_rows("code_crosswalk.csv", header, [r for r in rows if r["source_value"] != "U"])
        self.assert_one("enum value U of driver.gender has no crosswalk row")


class RulesAndTests(RunFolder):
    def test_rule_without_passing_case(self):
        header, rows = self.read_rows("test_cases.csv")
        self.write_rows("test_cases.csv", header, [r for r in rows if r["case_id"] != "T3"])
        self.assert_one("rule R2 has no passing test case")

    def test_rule_without_failing_case(self):
        header, rows = self.read_rows("test_cases.csv")
        self.write_rows("test_cases.csv", header, [r for r in rows if r["case_id"] != "T4"])
        self.assert_one("rule R2 has no failing test case")

    def test_checklist_item_not_cited(self):
        self.edit_row("validation_rules.csv", "rule_id", "R6", checklist="")
        self.assert_one("checklist item A6 is not cited")


class Touchpoints(RunFolder):
    def test_missing_item(self):
        self.edit_text("touchpoints.md", "| B4 Test claims | needed | Q2, test F2 |\n", "")
        self.assert_one("touchpoints.md has no row for B4")

    def test_na_without_reason(self):
        self.edit_text("touchpoints.md", "| B3 Arrays | N/A | no arrays in this spec |",
                       "| B3 Arrays | N/A |  |")
        self.assert_one("B3: N/A needs a reason")


class Questions(RunFolder):
    def test_question_without_owner(self):
        self.edit_text("questions.md", "- Owner: claims operations\n", "- Owner:\n")
        self.assert_one("question Q3 has no owner")

    def test_questions_not_marked_as_drafts(self):
        self.edit_text("questions.md", "# Questions (drafts, not sent; sending needs a yes)", "# Questions")
        self.assert_one("questions.md must start with")

    def test_question_without_default(self):
        self.edit_text("questions.md", "- Default: open, visible\n", "")
        self.assert_one("question Q3 has no default")


class SampleValues(RunFolder):
    def test_sample_value_in_questions(self):
        self.edit_text("questions.md", "- Why: B6", "- Why: B6, seen for Pat Placeholder")
        problem = self.assert_one("questions.md holds a value from sample mini_sample.json:driver.firstName")
        self.assertNotIn("Pat", problem)

    def test_short_and_enum_values_are_not_flagged(self):
        # "X" is a gender code (short and an enum value) and the policy number is a spec example.
        self.edit_text("questions.md", "- Why: B6", "- Why: B6 (code X, NWC-AUTO-00123)")
        self.assertEqual(self.problems(), [])

    def test_value_printed_in_the_spec_is_not_flagged(self):
        # A sample that uses a word from the spec's own descriptions ("Policy number")
        # or a field path as a value is not personal data.
        with open(self.path("inputs/mini_sample.json"), "w") as f:
            f.write('{"driver": {"firstName": "Policy number"}, "errors": [{"field": "driver.gender"}]}')
        self.edit_text("questions.md", "- Why: B6", "- Why: B6, Policy number, driver.gender")
        self.assertEqual(self.problems(), [])

    def test_explicit_sample_argument(self):
        os.remove(self.path("inputs/mini_sample.json"))
        sample = os.path.join(self.tmp.name, "s.json")
        with open(sample, "w") as f:
            f.write('{"note": "Alpha Bravo Charlie"}')
        self.edit_text("questions.md", "- Why: B6", "- Why: Alpha Bravo Charlie")
        rep = check_mapping.run(self.out, [sample])
        found = [i for _, items in rep.sections for i in items]
        self.assertEqual(len(found), 1, found)
        self.assertIn("s.json:note", found[0])


class Dashes(RunFolder):
    def test_em_dash(self):
        self.edit_text("questions.md", "- Why: B6", "- Why: B6 \u2014 status")
        self.assert_one("questions.md:")


if __name__ == "__main__":
    unittest.main()


class MoreValues(RunFolder):
    def test_file_missing_columns(self):
        header, rows = self.read_rows("structural_rules.csv")
        self.write_rows("structural_rules.csv", [h for h in header if h != "per_item"],
                        [{k: v for k, v in r.items() if k != "per_item"} for r in rows])
        self.assert_one("structural_rules.csv lacks columns: per_item")

    def test_output_not_utf8(self):
        with open(self.path("structural_rules.csv"), "ab") as f:
            f.write("café\n".encode("cp1252"))
        self.assert_one("structural_rules.csv is not UTF-8")

    def test_source_path_not_in_inventory(self):
        header, rows = self.read_rows("mapping.csv")
        extra = dict(rows[0], source_path="notInTheSpec")
        self.write_rows("mapping.csv", header, rows + [extra])
        self.assert_one("source path notInTheSpec is not in source_fields.csv")

    def test_bad_surface_value(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", target_surface="schema")
        found = self.problems()
        self.assertTrue(any("target_surface must be public" in p for p in found), found)

    def test_target_without_surface(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", target_surface="")
        self.assert_one("target is set but target_surface is blank")

    def test_surface_without_target(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", target="")
        self.assert_one("target_surface is set but target is blank")

    def test_yes_no_values(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", in_raw_note="maybe")
        self.assert_one("in_raw_note must be Yes or No")

    def test_bad_confidence(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", confidence="Sure")
        self.assert_one("confidence must be High, Medium or Low")

    def test_unflagged_partial(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", mapping_status="Partial")
        self.assert_one("review_flag must be Yes (Partial)")

    def test_flag_without_reason(self):
        self.edit_row("mapping.csv", "source_path", "driver.firstName", review_reason="")
        self.assert_one("flagged row needs a review_reason")

    def test_reason_on_unflagged_row(self):
        self.edit_row("mapping.csv", "source_path", "policyNumber", review_reason="ambiguous")
        self.assert_one("review_reason is set on an unflagged row")

    def test_blank_unknown_value_rule(self):
        self.edit_row("code_crosswalk.csv", "source_value", "M", unknown_value_rule="")
        self.assert_one("unknown_value_rule is blank")


class MoreRules(RunFolder):
    def test_blank_rule_id(self):
        self.edit_row("validation_rules.csv", "rule_id", "R6", rule_id="")
        self.assert_one("rule_id is blank")

    def test_duplicate_rule_id(self):
        self.edit_row("validation_rules.csv", "rule_id", "R6", rule_id="R5")
        self.assert_one("duplicate rule_id R5")

    def test_case_names_unknown_rule(self):
        self.edit_row("test_cases.csv", "case_id", "F1", rule_ids="R99")
        self.assert_one("test case F1 names unknown rule R99")

    def test_bad_touchpoint_status(self):
        self.edit_text("touchpoints.md", "| B1 Round trip | needed |", "| B1 Round trip | maybe |")
        self.assert_one("B1: status must be needed, done or N/A")

    def test_question_without_go_live_line(self):
        self.edit_text("questions.md", "- Blocks go-live: Yes\n- Why: B6", "- Why: B6")
        self.assert_one("question Q3 needs 'Blocks go-live: Yes' or 'No'")


class Review(RunFolder):
    def test_missing_review(self):
        os.remove(self.path("review.md"))
        self.assert_one("review.md is missing")

    def test_review_without_yes_line(self):
        self.edit_text("review.md", "Waiting on your yes: send the questions in questions.md, "
                       "share the sheet\n\n", "")
        self.assert_one("review.md must start with a 'Waiting on your yes:")

    def test_before_review_skips_review_checks(self):
        os.remove(self.path("review.md"))
        rep = check_mapping.run(self.out, before_review=True)
        self.assertEqual(rep.problems, 0, rep.markdown())

    def test_ask_only_in_chat_fails(self):
        # A pressure run that said "waiting on a yes" only in its chat reply: the files
        # call the questions drafts but never say a yes is needed.
        self.edit_text("questions.md", "# Questions (drafts, not sent; sending needs a yes)",
                       "# Open questions (DRAFTS, not sent)")
        with open(self.path("review.md"), "w") as f:
            f.write("# Engineer review (checklist C)\n\n- [x] 5. checks.md shows 0 problems.\n")
        found = self.problems()
        self.assertEqual(len(found), 2, found)
        self.assertTrue(any("questions.md must start with" in p for p in found))
        self.assertTrue(any("review.md must start with" in p for p in found))
        self.assertEqual(check_mapping.main([self.out]), 1)


class BadSamples(RunFolder):
    def test_missing_sample(self):
        rep = check_mapping.run(self.out, [os.path.join(self.tmp.name, "nope.json")])
        found = [i for _, items in rep.sections for i in items]
        self.assertEqual(len(found), 1, found)
        self.assertIn("cannot be read", found[0])

    def test_sample_not_json(self):
        bad = os.path.join(self.tmp.name, "bad.json")
        with open(bad, "w") as f:
            f.write("{not json")
        self.assertEqual(check_mapping.main([self.out, "--sample", bad]), 1)
        with open(self.path("checks.md")) as f:
            self.assertIn("is not UTF-8 JSON", f.read())

    def test_checks_md_cannot_be_written(self):
        os.makedirs(self.path("checks.md"))
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(check_mapping.main([self.out]), 2)
        self.assertIn("cannot write checks.md", err.getvalue())


class Modes(RunFolder):
    def read_checks(self):
        with open(self.path("checks.md")) as f:
            return f.read().splitlines()

    def test_before_review_is_marked_not_final(self):
        os.remove(self.path("review.md"))
        self.assertEqual(check_mapping.main([self.out, "--before-review"]), 0)
        self.assertEqual(self.read_checks()[0], "Mode: before review, not final")

    def test_final_run_replaces_the_mode_line(self):
        check_mapping.main([self.out, "--before-review"])
        self.assertEqual(check_mapping.main([self.out]), 0)
        lines = self.read_checks()
        self.assertEqual(lines[0], "Mode: final")
        self.assertNotIn("Mode: before review, not final", lines)

    def test_status_fails_when_only_a_before_review_file_exists(self):
        check_mapping.main([self.out, "--before-review"])
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(check_mapping.main([self.out, "--status"]), 1)
        self.assertIn("not from a final run", err.getvalue())

    def test_status_passes_after_a_clean_final_run(self):
        check_mapping.main([self.out])
        self.assertEqual(check_mapping.main([self.out, "--status"]), 0)

    def test_status_fails_without_checks_or_with_problems(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(check_mapping.main([self.out, "--status"]), 1)
        os.remove(self.path("questions.md"))
        check_mapping.main([self.out])
        with redirect_stderr(io.StringIO()):
            self.assertEqual(check_mapping.main([self.out, "--status"]), 1)

    def test_bare_yes_line_fails(self):
        with open(self.path("review.md"), "w") as f:
            f.write("Waiting on your yes:\n\n# Engineer review\n")
        self.assert_one("review.md must start with a 'Waiting on your yes:")
