import json
import unittest
from pathlib import Path

from engskills.prd_handoff import run


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).resolve().parents[1] / "examples/handoff.json").read_text())
        self.spec = self.data["ui_handoff"]

    def test_matrix_is_traceable_and_not_a_runtime_receipt(self):
        report = run(self.data)
        self.assertEqual("planned", report["status"])
        save, lookup = report["matrix"]
        self.assertEqual(["spec/booking#acceptance", "req-2"], save["prd"])
        self.assertEqual("Button", save["native_control"])
        self.assertEqual("lookup", save["reconcile_with"])
        self.assertEqual("read", lookup["mode"])

    def test_markers_cannot_move_between_controls_or_states(self):
        story = self.spec["sources"][1]
        story["html"] = story["html"].replace("data-action='submit'", "data-action='lookup'").replace(
            "data-component='refresh' data-action='lookup'", "data-component='refresh' data-action='submit'")
        self.assertIn("data-action", run(self.data)["findings"][0])

    def test_malformed_storyboard_is_a_finding(self):
        self.spec["sources"][1]["html"] = "<![bad]>"
        self.assertEqual("blocked", run(self.data)["status"])

    def test_unapproved_source_and_fixture_api_block(self):
        self.spec["sources"][1]["approved"] = False
        self.assertEqual("blocked", run(self.data)["status"])
        self.spec["sources"][1]["approved"] = True
        self.spec["sources"][2]["kind"] = "fixture"
        self.assertEqual("blocked", run(self.data)["status"])

    def test_missing_acceptance_id_or_state_and_unsafe_retry(self):
        self.spec["actions"][0]["requirements"] = ["ac-recover"]
        self.assertIn("missing an action", run(self.data)["findings"][0])
        self.spec["actions"][0]["requirements"] = ["ac-confirm"]
        self.spec["actions"][0]["reconcile_with"] = "submit"
        self.assertEqual("blocked", run(self.data)["status"])
        self.spec["actions"][0]["reconcile_with"] = "lookup"
        self.spec["actions"][1]["on_failure"] = "confirmed"
        self.assertEqual("blocked", run(self.data)["status"])
        self.spec["actions"][1]["on_failure"] = "checking"
        self.spec["states"].append({"id": "unlinked", "source": "story", "components": ["summary"]})
        self.assertIn("unreachable", run(self.data)["findings"][0])

    def make_receipts(self):
        checks = run(self.data)["matrix"]
        return [{"action": r["action"], "acceptance": r["acceptance"], "baseline": self.spec["baseline"],
                 "check_sha256": r["check_sha256"], "checkpoint": r["checkpoint"], "platform": self.spec["platform"],
                 "run_id": "sample-run", "observed": "Synthetic fixture observed the expected state",
                 "passed": True, "evidence": "sample-run/" + r["action"]} for r in checks]

    def test_receipts_match_current_design_and_platform(self):
        self.spec["receipts"] = self.make_receipts()
        self.assertEqual("passed", run(self.data)["status"])
        self.spec["sources"][1]["revision"] = "story-next"
        self.assertEqual("blocked", run(self.data)["status"])

    def test_missing_or_unmatched_receipts(self):
        receipts = self.make_receipts()
        for value in ([], None, [receipts[0], receipts[0]],
                      [dict(receipts[0], platform="Web"), receipts[1]],
                      [receipts[0], dict(receipts[1], evidence="")]):
            with self.subTest(value=value):
                self.spec["receipts"] = value
                self.assertEqual("blocked", run(self.data)["status"])
