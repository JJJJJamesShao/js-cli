import json
from pathlib import Path
import unittest

from engskills.bug_triage import run


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "bug.json"


def recorded_case():
    data = json.loads(EXAMPLE.read_text())
    bug = data["bug_report"]
    scope = run(data)["scope_id"]
    baseline, candidate = "a" * 40, "b" * 40

    def analysis(name, cause, observation):
        return {"analyst": name, "scope_id": scope, "sha": baseline, "status": "completed",
                "cause": cause, "observation": observation}

    def check(sha, name, status, expected, actual):
        return {"sha": sha, "scope_id": scope, "check": name, "status": status,
                "expected": expected, "actual": actual}

    bug["evidence"] = {
        "scope_id": scope, "baseline_sha": baseline, "candidate_sha": candidate,
        "diagnoses": [
            analysis("Reviewer A", "Header counts unfiltered rows.", "Two rows are visible below a count of three."),
            analysis("Reviewer B", "List query may be stale.", "Returning to the same filter reproduces it."),
        ],
        "decision": {"chosen_analyst": "Reviewer A", "owner": "notes UI", "probe": "Inspect filtered row count.",
                     "result": "Two records reach the list while three reach the header.",
                     "change": "Pass visible rows to the header."},
        "checks": {
            "before": check(baseline, bug["case_id"], "failed", "2 notes", "3 notes"),
            "after": check(candidate, bug["case_id"], "passed", "2 notes", "2 notes"),
            "regression": check(candidate, bug["regression_check"], "passed", "3 notes", "3 notes"),
        },
    }
    return data


class BugWorkflow(unittest.TestCase):
    def test_example_is_an_investigation_plan(self):
        result = run(json.loads(EXAMPLE.read_text()))
        self.assertEqual(result["status"], "planned")
        self.assertEqual(len(result["next_steps"]), 4)

    def test_missing_expectation_blocks(self):
        self.assertEqual(run({"bug_report": {"case_id": "notes"}})["status"], "blocked")

    def test_matched_evidence(self):
        result = run(recorded_case())
        self.assertEqual((result["status"], result["checks"]), ("passed", ["before", "after", "regression"]))

    def test_stale_scope(self):
        data = recorded_case()
        data["bug_report"]["steps"].append("Change filters again")
        self.assertEqual(run(data)["reason"], "evidence_does_not_match_the_reproduction")

    def test_unowned_or_disputed_diagnosis(self):
        data = recorded_case()
        data["bug_report"]["evidence"]["decision"]["chosen_analyst"] = "old report"
        self.assertEqual(run(data)["reason"], "decision_refers_to_unknown_diagnosis")

    def test_two_independent_records_required(self):
        data = recorded_case()
        data["bug_report"]["evidence"]["diagnoses"][1]["analyst"] = " REVIEWER A "
        self.assertEqual(run(data)["reason"], "need_distinct_analysts")

    def test_stale_or_misleading_evidence(self):
        for stage, key, value in (("regression", "sha", "a"*40), ("before", "status", "passed"),
                                  ("after", "actual", "3 notes"), ("regression", "status", "timeout")):
            with self.subTest(stage=stage, key=key):
                data = recorded_case()
                data["bug_report"]["evidence"]["checks"][stage][key] = value
                self.assertEqual(run(data)["stage"], stage)

    def test_no_changed_candidate(self):
        data = recorded_case()
        data["bug_report"]["evidence"]["candidate_sha"] = "a"*40
        self.assertEqual(run(data)["reason"], "need_distinct_baseline_and_candidate_digests")
