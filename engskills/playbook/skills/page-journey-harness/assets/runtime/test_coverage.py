"""Behavioral tests for the reusable gate and xcresult ownership adapter."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


def load_module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


coverage = load_module("coverage")
xcresult = load_module("xcresult_evidence")


def real_plan():
    return {"schema_version": 1, "readiness_status": "ready", "journeys": [
        {"id": "PageTests/testFlow", "launch_budget": 1, "checkpoints": [
            {"id": "FORM-EDIT", "page": "profile", "requirement_refs": ["AC-EDIT"],
             "checks": ["editing retains draft"]},
            {"id": "FORM-SAVE", "page": "profile", "requirement_refs": ["AC-SAVE"],
             "checks": ["save advances only after confirmation"]},
            {"id": "CHAT-ANSWER", "page": "chat", "requirement_refs": ["AC-ANSWER"],
             "checks": ["complete answer is visible"]}]},
        {"id": "PageTests/testFailure", "launch_budget": 1, "checkpoints": [
            {"id": "ERROR-RETRY", "page": "chat", "requirement_refs": ["AC-RETRY"],
             "checks": ["explicit retry preserves a single question"]}]}]}


def real_evidence():
    return {"schema_version": 1, "source_digest": "frozen-source-identity",
            "source_digest_after": "frozen-source-identity",
            "runner": {"exit_code": 0, "total": 2, "passed": 2, "failed": 0, "skipped": 0},
            "journeys": [{"id": journey["id"], "status": "passed", "launch_count": 1,
                          "checkpoints": [{"id": point["id"], "status": "passed"}
                                          for point in journey["checkpoints"]]}
                         for journey in real_plan()["journeys"]]}


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.plan, self.evidence = real_plan(), real_evidence()

    def reject(self, expected):
        report = coverage.verify(self.plan, self.evidence)
        self.assertEqual(report["result"], "failed")
        self.assertIn(expected, "\n".join(report["errors"]))
        return report

    def test_success_and_independent_journey_execution_order(self):
        self.evidence["journeys"].reverse()
        report = coverage.verify(self.plan, self.evidence)
        self.assertEqual(report["result"], "passed", report["errors"])
        self.assertEqual(report["counts"]["passed_checkpoints"], 4)
        self.assertEqual(report["unverified_checkpoints"], [])

    def test_empty_unintegrated_and_placeholder_plans_never_ready(self):
        for change in ({"journeys": []}, {"readiness_status": "integration_required"}):
            with self.subTest(change=change):
                self.plan = dict(real_plan(), **change)
                self.reject("plan")
        self.plan = real_plan()
        self.plan["journeys"][0]["checkpoints"][0]["checks"] = ["TODO"]
        self.reject("concrete nonempty strings")

    def test_early_failure_leaves_later_checks_unverified_even_if_claimed_passed(self):
        self.evidence["runner"].update(exit_code=65, passed=1, failed=1)
        self.evidence["journeys"][0]["status"] = "failed"
        self.evidence["journeys"][0]["checkpoints"][1]["status"] = "failed"
        report = self.reject("FORM-SAVE")
        self.assertEqual(report["passed_checkpoints"], ["FORM-EDIT", "ERROR-RETRY"])
        self.assertEqual([point["id"] for point in report["unverified_checkpoints"]],
                         ["FORM-SAVE", "CHAT-ANSWER"])
        self.assertEqual(report["completed_journeys"], ["PageTests/testFailure"])

    def test_missing_checkpoint_and_its_tail_cannot_pass(self):
        self.evidence["journeys"][0]["checkpoints"].pop(1)
        report = self.reject("checkpoint order/content")
        self.assertNotIn("CHAT-ANSWER", report["passed_checkpoints"])

    def test_missing_journey_is_unverified_and_unknown_journey_is_rejected(self):
        self.evidence["journeys"].pop()
        report = self.reject("missing journey")
        self.assertIn("ERROR-RETRY", [point["id"] for point in report["unverified_checkpoints"]])
        self.evidence["journeys"].append({"id": "Other/testUnexpected", "status": "passed",
                                         "launch_count": 1, "checkpoints": []})
        self.reject("unknown journey")

    def test_wrong_owner_unknown_and_duplicate_ids_fail(self):
        self.evidence["journeys"][0]["checkpoints"][0]["id"] = "ERROR-RETRY"
        self.reject("wrong journey owner")
        self.evidence = real_evidence()
        self.evidence["journeys"][0]["checkpoints"][0]["id"] = "UNDECLARED"
        self.reject("unknown checkpoint")
        self.evidence = real_evidence()
        self.evidence["journeys"].append(copy.deepcopy(self.evidence["journeys"][0]))
        report = self.reject("duplicate journey")
        self.assertNotIn("FORM-EDIT", report["passed_checkpoints"])

    def test_repeated_checkpoint_does_not_inflate_coverage(self):
        points = self.evidence["journeys"][0]["checkpoints"]
        points.insert(1, copy.deepcopy(points[0]))
        report = self.reject("duplicate checkpoint")
        self.assertEqual(report["counts"]["passed_checkpoints"], 1)

    def test_skip_and_runner_success_cannot_replace_actual_evidence(self):
        self.evidence["runner"]["skipped"] = 1
        self.evidence["journeys"][0]["status"] = "skipped"
        self.evidence["journeys"][0]["checkpoints"] = []
        report = self.reject("runner.skipped")
        self.assertEqual(report["counts"]["unverified_checkpoints"], 3)

    def test_extra_launch_rejects_entire_affected_journey(self):
        self.evidence["journeys"][0]["launch_count"] = 2
        report = self.reject("launch_count must be 1..1")
        self.assertNotIn("FORM-EDIT", report["passed_checkpoints"])

    def test_multiple_launch_budget_requires_isolation_reason(self):
        self.plan["journeys"][0]["launch_budget"] = 2
        self.reject("concrete isolation_reason")
        self.plan["journeys"][0]["isolation_reason"] = "verify draft persistence across a cold launch"
        self.evidence["journeys"][0]["launch_count"] = 2
        self.assertEqual(coverage.verify(self.plan, self.evidence)["result"], "passed")

    def test_source_mutation_invalidates_all_points(self):
        self.evidence["source_digest_after"] = "changed-source-identity"
        report = self.reject("source was not frozen")
        self.assertEqual(report["counts"]["passed_checkpoints"], 0)
        self.assertEqual(report["counts"]["unverified_checkpoints"], 4)

    def test_strict_types_reject_booleans_and_malformed_children(self):
        mutations = [(lambda value: value["runner"].update(total=True), "runner.total"),
                     (lambda value: value["journeys"][0].update(launch_count=True), "launch_count"),
                     (lambda value: value["journeys"][0]["checkpoints"].__setitem__(0, None), "malformed checkpoint"),
                     (lambda value: value.update(journeys={}), "must be an array")]
        for mutate, error in mutations:
            with self.subTest(error=error):
                self.evidence = real_evidence()
                mutate(self.evidence)
                self.reject(error)

    def test_malformed_json_cli_writes_failure_report_and_exits_one(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "plan.json").write_text(json.dumps(self.plan))
            (root / "evidence.json").write_text("{")
            result = subprocess.run([sys.executable, "-B", str(ROOT / "coverage.py"),
                                     "--plan", str(root / "plan.json"),
                                     "--evidence", str(root / "evidence.json"),
                                     "--output", str(root / "coverage.json")], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            report = json.loads((root / "coverage.json").read_text())
            self.assertEqual(report["result"], "failed")
            self.assertIn("input error", report["errors"][0])


class XCResultTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.summary = {"result": "Passed", "totalTestCount": 2, "passedTests": 2,
                        "failedTests": 0, "skippedTests": 0, "expectedFailures": 0}

    def export(self, owner_override=None, duplicate=False, failure=False):
        groups = []
        sequence = 0
        for journey in real_evidence()["journeys"]:
            attachments = []
            values = [("checkpoint", dict(schema_version=1, journey=journey["id"],
                                         checkpoint_id=point["id"], status=point["status"], launch_count=1))
                      for point in journey["checkpoints"]]
            if duplicate:
                values.insert(1, copy.deepcopy(values[0]))
            values.append(("journey", dict(schema_version=1, journey=journey["id"],
                                          checkpoint_ids=[point["id"] for point in journey["checkpoints"]],
                                          status="passed", launch_count=1)))
            for kind, payload in values:
                filename = f"{sequence:04d}-opaque-export.json"
                (self.root / filename).write_text(json.dumps(payload))
                attachments.append({"exportedFileName": filename,
                    "suggestedHumanReadableName": "harness-" + kind + "-" + payload.get("checkpoint_id", "completion") + "_0_UUID.json",
                    "timestamp": sequence + 100.0, "isAssociatedWithFailure": failure})
                sequence += 1
            # Exporter list order is not execution order. Timestamp order is.
            attachments.reverse()
            groups.append({"testIdentifier": (owner_override or journey["id"]) + "()", "attachments": attachments})
        (self.root / "manifest.json").write_text(json.dumps(groups))

    def evidence(self):
        return xcresult.adapt(self.summary, self.root, "frozen-source-identity", "frozen-source-identity", 0)

    def test_real_export_shape_and_timestamp_order_feed_gate(self):
        self.export()
        evidence = self.evidence()
        self.assertEqual(evidence["adapter_errors"], [])
        report = coverage.verify(real_plan(), evidence)
        self.assertEqual(report["result"], "passed", report["errors"])

    def test_cold_launch_counts_can_increase_within_an_explicit_budget(self):
        self.export()
        for index, count in enumerate((1, 2, 2, 2)):
            path = self.root / f"{index:04d}-opaque-export.json"
            payload = json.loads(path.read_text())
            payload["launch_count"] = count
            path.write_text(json.dumps(payload))
        plan = real_plan()
        plan["journeys"][0].update(launch_budget=2,
                                  isolation_reason="verify saved state after a cold launch")
        evidence = self.evidence()
        self.assertEqual(evidence["adapter_errors"], [])
        self.assertEqual(evidence["journeys"][0]["launch_count"], 2)
        report = coverage.verify(plan, evidence)
        self.assertEqual(report["result"], "passed", report["errors"])

    def test_cold_launch_count_regression_or_wrong_completion_rejects_evidence(self):
        for counts, expected_error in (((2, 1, 2, 2), "launch counts decrease"),
                                       ((1, 2, 2, 1), "completion launch_count differs")):
            with self.subTest(counts=counts):
                self.export()
                for index, count in enumerate(counts):
                    path = self.root / f"{index:04d}-opaque-export.json"
                    payload = json.loads(path.read_text())
                    payload["launch_count"] = count
                    path.write_text(json.dumps(payload))
                evidence = self.evidence()
                self.assertIn(expected_error, "\n".join(evidence["adapter_errors"]))
                self.assertEqual(coverage.verify(real_plan(), evidence)["result"], "failed")

    def test_claimed_owner_cannot_override_manifest_owner(self):
        self.export(owner_override="OtherTests/testUnrelated")
        evidence = self.evidence()
        self.assertTrue(any("xcresult owner" in error for error in evidence["adapter_errors"]))
        report = coverage.verify(real_plan(), evidence)
        self.assertEqual(report["result"], "failed")
        self.assertEqual(report["counts"]["passed_checkpoints"], 0)

    def test_duplicate_and_failure_associated_attachments_remain_rejected(self):
        for flags in ({"duplicate": True}, {"failure": True}):
            with self.subTest(flags=flags):
                self.export(**flags)
                evidence = self.evidence()
                self.assertEqual(coverage.verify(real_plan(), evidence)["result"], "failed")
                if flags.get("duplicate"):
                    self.assertEqual(len(evidence["journeys"][0]["checkpoints"]), 4)
                else:
                    self.assertEqual(evidence["journeys"][0]["checkpoints"][0]["status"], "failed")

    def test_green_payloads_cannot_override_failed_or_skipped_summary(self):
        self.export()
        self.summary.update(result="Failed", passedTests=1, failedTests=1)
        self.assertEqual(coverage.verify(real_plan(), self.evidence())["result"], "failed")
        self.summary.update(result="Passed", passedTests=1, failedTests=0, skippedTests=1)
        self.assertEqual(coverage.verify(real_plan(), self.evidence())["result"], "failed")

    def test_missing_export_and_bad_payload_report_diagnostics(self):
        self.assertTrue(self.evidence()["adapter_errors"])
        self.export()
        (self.root / "0000-opaque-export.json").write_text('{"schema_version":1,"status":[]}')
        evidence = self.evidence()
        self.assertTrue(evidence["adapter_errors"])
        self.assertEqual(coverage.verify(real_plan(), evidence)["result"], "failed")


if __name__ == "__main__":
    unittest.main()
