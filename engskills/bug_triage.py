"""Plan an investigation or evaluate supplied before/after observations."""

import hashlib
import json
import re


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", value)


def _hold(reason, **fields):
    return {"status": "blocked", "reason": reason, **fields}


def run(data: dict) -> dict:
    report = data.get("bug_report") if isinstance(data, dict) else None
    if not isinstance(report, dict):
        return _hold("missing_bug_report")
    fields = ("case_id", "environment", "expected", "actual", "expected_basis",
              "regression_check", "regression_expected")
    missing = [key for key in fields if not _text(report.get(key))]
    steps = report.get("steps")
    if not isinstance(steps, list) or not steps or not all(_text(step) for step in steps):
        missing.append("steps")
    if missing:
        return _hold("incomplete_reproduction", missing=missing)
    if report["expected"] == report["actual"] or report["case_id"] == report["regression_check"]:
        return _hold("reproduction_and_regression_must_distinguish_outcomes")

    scope = {key: report[key] for key in (*fields, "steps")}
    snapshot = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
    if "evidence" not in report:
        return {
            "status": "planned", "decision": "investigate", "scope_id": snapshot,
            "next_steps": [
                {"action": "reproduce", "environment": report["environment"], "steps": steps,
                 "expected": report["expected"], "expected_basis": report["expected_basis"]},
                {"action": "collect_two_independent_diagnoses",
                 "question": "At which boundary does the first observed value diverge?"},
                {"action": "adjudicate", "required": "Name the owner, cause and a probe distinguishing alternatives."},
                {"action": "repair_and_replay", "checks": [report["case_id"], report["regression_check"]]},
            ],
        }

    evidence = report["evidence"]
    if not isinstance(evidence, dict) or evidence.get("scope_id") != snapshot:
        return _hold("evidence_does_not_match_the_reproduction", scope_id=snapshot)
    before, after = evidence.get("baseline_sha"), evidence.get("candidate_sha")
    if not _sha(before) or not _sha(after) or before == after:
        return _hold("need_distinct_baseline_and_candidate_digests")
    analyses = evidence.get("diagnoses")
    if not isinstance(analyses, list) or len(analyses) < 2:
        return _hold("need_independent_diagnoses")
    names = set()
    for opinion in analyses:
        if (not isinstance(opinion, dict) or opinion.get("scope_id") != snapshot
                or opinion.get("sha") != before or opinion.get("status") != "completed"
                or not all(_text(opinion.get(key)) for key in ("analyst", "cause", "observation"))):
            return _hold("incomplete_or_stale_diagnosis")
        name = opinion["analyst"].strip().casefold()
        if name in names:
            return _hold("need_distinct_analysts")
        names.add(name)
    judgment = evidence.get("decision")
    if not isinstance(judgment, dict) or not all(_text(judgment.get(key)) for key in
                                                ("chosen_analyst", "owner", "probe", "result", "change")):
        return _hold("missing_causal_decision")
    if judgment["chosen_analyst"].strip().casefold() not in names:
        return _hold("decision_refers_to_unknown_diagnosis")

    checks = evidence.get("checks")
    required = (
        ("before", before, report["case_id"], "failed", report["expected"], report["actual"]),
        ("after", after, report["case_id"], "passed", report["expected"], report["expected"]),
        ("regression", after, report["regression_check"], "passed",
         report["regression_expected"], report["regression_expected"]),
    )
    for stage, sha, check, status, expected, actual in required:
        receipt = checks.get(stage) if isinstance(checks, dict) else None
        bindings = {"sha": sha, "scope_id": snapshot, "check": check, "status": status,
                    "expected": expected, "actual": actual}
        if not isinstance(receipt, dict) or any(receipt.get(k) != v for k, v in bindings.items()):
            return _hold("missing_or_conflicting_observation", stage=stage)
    return {
        "status": "passed", "decision": "recorded_repair_verified", "scope_id": snapshot,
        "case_id": report["case_id"], "candidate_sha": after, "owner": judgment["owner"],
        "evidence_scope": "submitted_observations", "checks": [stage[0] for stage in required],
    }
