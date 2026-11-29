import json
from pathlib import Path
import unittest

from engskills.change_review import run


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "review.json"


def recorded_review():
    data = json.loads(EXAMPLE.read_text())
    review = data["change_review"]
    brief, sha = run(data)["brief_id"], review["candidate_sha"]
    reviews = [
        {"reviewer": name, "brief_id": brief, "sha": sha, "status": "completed",
         "files": list(review["files"]), "findings": []}
        for name in ("Peer A", "Peer B")
    ]
    review["evidence"] = {
        "reviews": reviews, "verification": {
            "brief_id": brief, "sha": sha, "status": "passed", "check": review["check"],
            "expected": review["expected"], "actual": "2 notes",
        },
    }
    return data


def disputed(data):
    review = data["change_review"]
    evidence = review["evidence"]
    finding = {"id": "a-1", "file": "notes/header.py", "line": 15,
               "trigger": "Select empty filter", "impact": "Could keep the last count.",
               "observation": "Counter is retained before a new filter dispatches."}
    evidence["reviews"][0]["findings"] = [finding]
    countercheck = dict(evidence["verification"], check="a-1", expected="0 notes", actual="0 notes")
    evidence["dispositions"] = [{"finding_id": "a-1", "resolution": "disproved",
                                 "reason": "Empty visible rows immediately clear the header.",
                                 "countercheck": countercheck}]


class ReviewWorkflow(unittest.TestCase):
    def test_example_supplies_frozen_brief(self):
        data = json.loads(EXAMPLE.read_text())
        planned = run(data)
        self.assertEqual(planned["status"], "planned")
        data["change_review"]["files"].reverse()
        self.assertEqual(run(data)["brief_id"], planned["brief_id"])

    def test_incomplete_input_or_invalid_file(self):
        self.assertEqual(run({"change_review": {}})["status"], "blocked")
        data = recorded_review()
        data["change_review"]["files"][0] = "../notes/header.py"
        self.assertEqual(run(data)["status"], "blocked")

    def test_two_reports_plus_passing_observation(self):
        self.assertEqual(run(recorded_review())["status"], "passed")

    def test_same_reviewer_twice(self):
        data = recorded_review()
        data["change_review"]["evidence"]["reviews"][1]["reviewer"] = " PEER A "
        self.assertEqual(run(data)["reason"], "need_distinct_reviewers")

    def test_findings_need_real_disposition(self):
        data = recorded_review()
        disputed(data)
        self.assertEqual(run(data)["disproved_findings"], ["a-1"])
        evidence = data["change_review"]["evidence"]
        evidence["dispositions"][0]["countercheck"]["actual"] = "2 notes"
        self.assertEqual(run(data)["reason"], "need_counterevidence_for_finding")
        evidence["dispositions"].clear()
        self.assertEqual(run(data)["findings"], ["a-1"])
        evidence["reviews"][0]["findings"][0]["file"] = "another/file.py"
        self.assertEqual(run(data)["reason"], "invalid_finding_location")

    def test_stale_snapshot_partial_coverage_or_timeout(self):
        for key, value in (("sha", "b"*40), ("status", "timeout"), ("files", ["notes/header.py"])):
            with self.subTest(key=key):
                data = recorded_review()
                data["change_review"]["evidence"]["reviews"][0][key] = value
                self.assertEqual(run(data)["status"], "blocked")

    def test_no_self_certification_by_reviewers(self):
        for key, value in (("status", "timeout"), ("actual", "3 notes"), ("brief_id", "outdated")):
            with self.subTest(key=key):
                data = recorded_review()
                data["change_review"]["evidence"]["verification"][key] = value
                self.assertEqual(run(data)["reason"], "missing_or_conflicting_behavior_check")

    def test_claiming_fixed_in_reviewed_revision_is_insufficient(self):
        data = recorded_review()
        disputed(data)
        data["change_review"]["evidence"]["dispositions"][0]["resolution"] = "fixed"
        self.assertEqual(run(data)["reason"], "repair_requires_a_new_review")
