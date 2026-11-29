import copy
import unittest

from engskills.state_write import run


def contract(**overrides):
    value = dict(operation="reserve parts", initial_value=8, corrected_value=6,
                 persistent=True, correctable=True, cached_reads=True, external_effect=True)
    value.update(overrides)
    return value


def sample_observations(plan):
    # Synthetic harness output for a known-good run, mutated by the negative controls below.
    cases = {item["id"]: copy.deepcopy(item["expected"]) for item in plan["checks"]}
    return {"plan_id": plan["plan_id"], "run_id": "synthetic-reservation-run-1", "cases": cases}


class StateAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.data = {"state_contract": contract()}
        self.plan = run(self.data)

    def grade(self, observations):
        return run(dict(self.data, observations=observations))

    def test_plan_and_grade_are_distinct(self):
        self.assertEqual(self.plan["status"], "planned")
        self.assertEqual(len(self.plan["checks"]), 7)
        result = self.grade(sample_observations(self.plan))
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["evidence_scope"], "submitted_measurements")

    def test_incomplete_observations_and_wrong_run_metadata_are_blocked(self):
        for item in [None, {}, {"run_id": "", "cases": {}, "plan_id": self.plan["plan_id"]}]:
            with self.subTest(item=item):
                self.assertEqual(self.grade(item)["status"], "blocked")
        seen = sample_observations(self.plan)
        seen["cases"].pop("concurrent")
        self.assertIn("concurrent: missing measurements", self.grade(seen)["issues"])

    def test_state_change_invalidates_old_plan_digest(self):
        seen = sample_observations(self.plan)
        self.data["state_contract"]["operation"] = "cancel a reservation"
        self.assertIn("observations.plan_id does not match this plan", self.grade(seen)["issues"])

    def test_anomalies_at_owner_and_at_client_are_detected(self):
        for case, field, bad in [
            ("replay", "distinct_request_keys", 2),
            ("concurrent", "overlap_observed", False),
            ("restart", "committed_effects", 2),
            ("correction", "current_value", 8),
            ("reconciled-receipt", "calls_to_peer_write", 2),
            ("unresolved-receipt", "local_status", "confirmed"),
            ("cached-read", "displayed_version_after_late_reply", 1),
            ("cached-read", "query_value", 8),
        ]:
            with self.subTest(case=case, field=field):
                seen = sample_observations(self.plan)
                seen["cases"][case][field] = bad
                result = self.grade(seen)
                self.assertEqual(result["status"], "blocked")
                self.assertIn(case + "." + field + ":", result["issues"][0])

    def test_counts_and_booleans_are_strict(self):
        seen = sample_observations(self.plan)
        seen["cases"]["concurrent"]["committed_effects"] = True
        self.assertEqual(self.grade(seen)["status"], "blocked")
        seen = sample_observations(self.plan)
        seen["cases"]["replay"]["passed"] = True
        self.assertEqual(self.grade(seen)["status"], "blocked")

    def test_checks_follow_declared_capabilities(self):
        c = contract(correctable=False, persistent=False, external_effect=False)
        c.pop("corrected_value")
        checks = {item["id"]: item for item in run({"state_contract": c})["checks"]}
        self.assertEqual(set(checks), {"concurrent", "replay", "cached-read"})
        self.assertEqual(checks["cached-read"]["expected"]["query_version"], 1)
        self.assertEqual(checks["cached-read"]["expected"]["query_value"], 8)
        self.assertIn("missing record", checks["cached-read"]["procedure"])

    def test_invalid_or_ambiguous_contracts_fail_closed(self):
        for item in [{}, None, contract(correctable=1), contract(corrected_value=float("inf")),
                     contract(initial_value=8, corrected_value=8), contract(something=True)]:
            with self.subTest(item=item):
                self.assertEqual(run({"state_contract": item})["status"], "blocked")

    def test_contract_key_order_does_not_change_digest(self):
        reversed_contract = dict(reversed(list(self.data["state_contract"].items())))
        self.assertEqual(run({"state_contract": reversed_contract})["plan_id"], self.plan["plan_id"])


if __name__ == "__main__":
    unittest.main()
