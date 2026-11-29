import json
import unittest
from pathlib import Path

from engskills.cost_orchestrator import run


class CostTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).resolve().parents[1] / "examples/orchestration.json").read_text())
        self.spec = self.data["orchestration"]

    def test_rolling_schedule_and_profile_choice(self):
        result = run(self.data)
        self.assertEqual("planned", result["status"])
        slots = {r["task"]: r for r in result["schedule"]}
        self.assertEqual(0, slots["help"]["start"])
        self.assertEqual(slots["contract"]["end"], slots["client"]["start"])
        self.assertLess(slots["review"]["start"], slots["help"]["end"])
        self.assertEqual("general", slots["client"]["profile"])
        self.assertEqual("specialist", slots["contract"]["profile"])
        self.assertEqual(17, result["cost_with_reserve"])

    def test_path_and_shared_machine_conflicts(self):
        for resource in ("repo/schema/v2", "device/simulator"):
            with self.subTest(resource=resource):
                self.spec["tasks"][0]["writes"] = ["repo/schema", "device/simulator"]
                self.spec["tasks"][2]["reads"] = [resource]
                slots = {r["task"]: r for r in run(self.data)["schedule"]}
                self.assertTrue(slots["contract"]["end"] <= slots["help"]["start"]
                                or slots["help"]["end"] <= slots["contract"]["start"])

    def test_cycle_unknown_dependency_or_skill_blocks(self):
        task = self.spec["tasks"][0]
        for key, value in (("depends_on", ["review"]), ("depends_on", ["missing"]), ("needs", ["absent"])):
            with self.subTest(key=key, value=value):
                old = task.get(key, [])
                task[key] = value
                self.assertEqual("blocked", run(self.data)["status"])
                task[key] = old

    def test_budget_counts_prior_spend_and_reserve_and_rejects_booleans(self):
        for budget in (16, True, -1):
            self.spec["budget"] = budget
            self.assertEqual([], run(self.data)["schedule"])
        del self.spec["budget"]
        self.assertEqual("planned", run(self.data)["status"])

    def receipts(self):
        result = {}
        for t in self.spec["tasks"]:
            result[t["id"]] = {
                "revision": "r-" + t["id"], "worker": t["id"], "actual_cost": 1, "artifact": t["artifact"],
                "input_revisions": {p: "r-" + p for p in t.get("depends_on", [])}, "acceptance": t["acceptance"],
                "passed": True, "evidence": "sample-run/" + t["id"],
            }
        return result

    def test_receipt_validation_and_actual_budget(self):
        self.spec["receipts"] = self.receipts()
        result = run(self.data)
        self.assertEqual("passed", result["status"])
        self.assertEqual(9, result["cost_with_reserve"])
        self.spec["receipts"]["help"]["actual_cost"] = 99
        self.assertEqual("blocked", run(self.data)["status"])

    def test_stale_dependency_self_review_and_empty_evidence(self):
        for name, key, value in (("review", "input_revisions", {"client": "old"}), ("review", "worker", "client"),
                                 ("client", "evidence", ""), ("contract", "passed", False)):
            with self.subTest(name=name, key=key):
                self.spec["receipts"] = self.receipts()
                self.spec["receipts"][name][key] = value
                self.assertEqual("blocked", run(self.data)["status"])
        self.spec["receipts"] = {}
        self.assertEqual("blocked", run(self.data)["status"])
