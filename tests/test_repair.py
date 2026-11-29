import copy
import json
import unittest
from pathlib import Path

from engskills.repair_triage import run


class RepairTriageTests(unittest.TestCase):
    def setUp(self):
        fixture = Path(__file__).resolve().parents[1] / "examples" / "repair.json"
        self.data = json.loads(fixture.read_text(encoding="utf-8"))
        self.receipt = self.data["failure_receipt"]

    def assert_held(self, reason):
        result = run(self.data)
        self.assertEqual((result["status"], result["decision"]), ("blocked", "hold"))
        self.assertEqual(result["reason"], reason)
        self.assertNotIn("allowed_files", result)

    def test_public_example_scopes_only_the_approved_file(self):
        result = run(self.data)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["decision"], "ready_for_scoped_repair")
        self.assertEqual(result["owner"], "labels")
        self.assertEqual(result["allowed_files"], ["src/labels.py"])

    def test_hidden_failure_alone_cannot_be_assigned(self):
        del self.receipt["public"]
        self.assert_held("needs_public_reproduction")

    def test_identical_public_values_cannot_prove_failure(self):
        self.receipt["public"]["actual"] = self.receipt["public"]["expected"]
        self.assert_held("public_status_disagrees_with_observation")

    def test_independent_success_disagrees_with_public_failure(self):
        self.receipt["independent"]["status"] = "passed"
        self.assert_held("observations_disagree")

    def test_archive_evidence_on_other_candidate_is_rejected(self):
        self.receipt["archive"] = {**self.receipt["independent"], "candidate_sha": "b" * 40}
        self.assert_held("candidate_mismatch")

    def test_mismatched_public_check_or_file(self):
        for key, wrong_value in (("check", "other"), ("file", "src/other.py")):
            with self.subTest(key=key):
                public = self.receipt["public"]
                original = public[key]
                public[key] = wrong_value
                self.assert_held("observation_scope_mismatch")
                public[key] = original

    def test_timeout_is_not_a_public_reproduction(self):
        self.receipt["public"]["status"] = "timeout"
        self.assert_held("observation_inconclusive")

    def test_unowned_file_blocks_even_with_a_claimed_owner(self):
        self.receipt["owner"] = "self-appointed"
        self.data["ownership"] = {}
        self.assert_held("missing_approved_owner")

    def test_extra_file_or_path_pattern_is_not_authorized(self):
        self.receipt["requested_files"] = ["src/labels.py", "src/other.py"]
        self.assert_held("scope_must_be_one_exact_file")
        del self.receipt["requested_files"]
        for pattern in ("src/*.py", "src/../src/labels.py", "/src/labels.py", "src/",
                        ".git/config", "src/.GiT/index", ".gitmodules"):
            with self.subTest(pattern=pattern):
                self.receipt["file"] = pattern
                self.assert_held("scope_must_be_one_exact_file")

    def test_all_three_existing_results_required_to_report_green(self):
        self.receipt["public"].update(status="passed", actual="café")
        self.receipt["independent"]["status"] = "passed"
        self.assert_held("missing_verification_stage")
        self.receipt["archive"] = copy.deepcopy(self.receipt["independent"])
        result = run(self.data)
        self.assertEqual(result["decision"], "recorded_checks_passed")
        self.assertNotIn("allowed_files", result)


if __name__ == "__main__":
    unittest.main()
