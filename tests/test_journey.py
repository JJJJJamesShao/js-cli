import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from engskills.journey_harness import run


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "journey.json"


class JourneyEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.original = Path.cwd()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "project"
        self.root.mkdir()
        os.chdir(self.root)
        self.addCleanup(os.chdir, self.original)
        self.data = json.loads(EXAMPLE.read_text())
        self.contract = self.data["journey_contract"]
        self.plan = run(self.data)
        self.env = self.contract["environments"][0]
        self.report = {"run_id": "synthetic-1", "plan_id": self.plan["plan_id"],
                       "environment": self.env, "source_before": self.contract["source_digest"],
                       "source_after": self.contract["source_digest"], "adapter_errors": [],
                       "runner_artifact": self.file("runner.log", b"synthetic run, not a device"),
                       "runner": {"exit_code": 0, "total": 1, "passed": 1, "skipped": 0, "failed": 0},
                       "journeys": [{"id": "Library/addBook", "status": "passed", "launch_count": 1,
                                     "checkpoints": [{"id": "catalog", "status": "passed", "launch": 1},
                                                     {"id": "saved", "status": "passed", "launch": 1}]}]}

    def file(self, name, content):
        data = content if isinstance(content, bytes) else json.dumps(content).encode()
        Path(name).write_bytes(data)
        return {"path": name, "sha256": hashlib.sha256(data).hexdigest()}

    def grade(self, report):
        return run(dict(self.data, journey_receipts={self.env: self.file("report.json", report)}))

    def test_plan_pass_and_structural_readiness(self):
        self.assertEqual(self.plan["status"], "planned")
        result = self.grade(self.report)
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["coverage"][self.env]["covered"], ["catalog", "saved"])
        self.contract["readiness"]["design"]["constraint"] = " "
        self.assertEqual(run(self.data)["status"], "blocked")

    def test_failed_or_missing_predecessor_suppresses_later_success(self):
        for mode in ("first_failed", "wrong_order", "missing_first", "missing_last", "duplicate"):
            with self.subTest(mode=mode):
                report = copy.deepcopy(self.report)
                points = report["journeys"][0]["checkpoints"]
                if mode == "first_failed":
                    points[0]["status"] = "failed"
                elif mode == "wrong_order":
                    points.reverse()
                elif mode == "missing_first":
                    points.pop(0)
                elif mode == "missing_last":
                    points.pop()
                else:
                    points.append(dict(points[-1]))
                result = self.grade(report)
                self.assertEqual(result["status"], "blocked")
                self.assertIn("saved", result["coverage"][self.env]["uncovered"])

    def test_runner_counters_and_source_drift(self):
        for patch in ({"source_after": "b" * 64}, {"run_id": ""}, {"plan_id": "different"},
                      {"environment": "other"}, {"adapter_errors": ["orphan attachment"]},
                      {"runner": {**self.report["runner"], "skipped": 1}},
                      {"runner": {**self.report["runner"], "exit_code": False}}):
            with self.subTest(patch=patch):
                self.assertEqual(self.grade({**self.report, **patch})["status"], "blocked")

    def test_budget_ownership_and_missing_environment(self):
        row = self.report["journeys"][0]
        for patch in ({"id": "Wrong/Test"}, {"launch_count": 2}, {"launch_count": True},
                      {"checkpoints": [{**row["checkpoints"][0], "launch": 0}]}):
            with self.subTest(patch=patch):
                result = self.grade({**self.report, "journeys": [{**row, **patch}]})
                self.assertEqual(result["status"], "blocked")
        self.contract["environments"].append("large-tablet")
        self.report["plan_id"] = run(self.data)["plan_id"]
        result = self.grade(self.report)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["coverage"]["large-tablet"]["covered"], [])

    def test_checkpoint_scope_and_restart_reason(self):
        journey = self.contract["journeys"][0]
        journey["launch_budget"] = 2
        self.assertEqual(run(self.data)["status"], "blocked")
        journey["isolation_reason"] = "Verify the saved list persists across a restart"
        self.report["plan_id"] = run(self.data)["plan_id"]
        row = self.report["journeys"][0]
        row["launch_count"] = 2
        row["checkpoints"][-1]["launch"] = 2
        self.assertEqual(self.grade(self.report)["status"], "passed")
        self.contract["journeys"].append({**journey, "id": "Other/Test"})
        self.assertEqual(run(self.data)["status"], "blocked")

    def test_missing_tampered_external_or_repeated_key_report(self):
        ref = self.file("report.json", self.report)
        for target in ("../outside.json", "missing.json"):
            result = run(dict(self.data, journey_receipts={self.env: {**ref, "path": target}}))
            self.assertEqual(result["status"], "blocked")
        Path("runner.log").write_text("changed")
        self.assertEqual(self.grade(self.report)["status"], "blocked")
        raw = json.dumps(self.report).replace('"environment":', '"environment":"wrong","environment":')
        duplicate = self.file("duplicate.json", raw.encode())
        result = run(dict(self.data, journey_receipts={self.env: duplicate}))
        self.assertTrue(any("UTF-8 JSON" in issue for issue in result["issues"]))
