"""Generate state-write scenarios and grade submitted measurements offline."""

import hashlib
import json
import math


FEATURES = ("persistent", "correctable", "external_effect", "cached_reads")
REQUIRED = {"operation", "initial_value", *FEATURES}


def _canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _scalar(value):
    return value is None or type(value) in (str, int, bool) or (
        type(value) is float and math.isfinite(value)
    )


def _contract_issues(contract):
    if not isinstance(contract, dict):
        return ["state_contract must be an object"]
    issues = []
    for name in sorted(REQUIRED - contract.keys()):
        issues.append("Missing state_contract." + name)
    for name in sorted(contract.keys() - (REQUIRED | {"corrected_value"})):
        issues.append("Unknown state_contract field: " + name)
    if not isinstance(contract.get("operation"), str) or not contract["operation"].strip():
        issues.append("operation must name the action under test")
    for name in FEATURES:
        if name in contract and type(contract[name]) is not bool:
            issues.append(name + " must be a JSON boolean")
    if "initial_value" in contract and not _scalar(contract["initial_value"]):
        issues.append("initial_value must be a finite JSON scalar")
    if contract.get("correctable") is True:
        if "corrected_value" not in contract or not _scalar(contract["corrected_value"]):
            issues.append("A correctable operation needs a scalar corrected_value")
        elif "initial_value" in contract and _scalar(contract["initial_value"]):
            if _canonical(contract["initial_value"]) == _canonical(contract["corrected_value"]):
                issues.append("Use distinguishable initial_value and corrected_value")
    elif "corrected_value" in contract:
        issues.append("corrected_value is valid only with correctable=true")
    return issues


def _plan(contract):
    value = contract["initial_value"]
    current = {"record_count": 1, "current_version": 1, "current_value": value}
    checks = []

    def add(case_id, procedure, expected):
        checks.append({"id": case_id, "procedure": procedure, "expected": expected})

    add("replay", "On an empty fixture, submit one operation twice with the same request key. "
        "Count writes at the owner of the state, then read the record.",
        {"submissions": 2, "distinct_request_keys": 1, "committed_effects": 1, **current})
    add("concurrent", "Use a barrier to overlap two submissions with the same key. "
        "Wait for both responses and read the owner's committed state.",
        {"submissions": 2, "distinct_request_keys": 1, "overlap_observed": True,
         "committed_effects": 1, **current})
    if contract["persistent"]:
        add("restart", "Commit once, replace the process preserving its data, and replay the same key. "
            "Read the record from a fresh client and count effects at the owner.",
            {"process_restarted": True, "same_key_replayed": True, "committed_effects": 1, **current})
    if contract["correctable"]:
        add("correction", "Commit the initial value, correct the same record with a new key, then "
            "replay the original command. Read the current record separately from the reply.",
            {"same_record": True, "original_request_replayed": True, "committed_effects": 2,
             "record_count": 1, "current_version": 2, "current_value": contract["corrected_value"]})
    if contract["external_effect"]:
        boundary = "Restart preserving local state, then " if contract["persistent"] else "Then "
        common = {"peer_committed_before_disconnect": True, "calls_to_peer_write": 1,
                  "peer_effects": 1, "event_replayed": True}
        if contract["persistent"]:
            common["process_restarted"] = True
        add("unresolved-receipt", "Let the peer commit once, drop its response, and make authoritative "
            "lookup unavailable. " + boundary + "replay the event. Inspect the local status and peer log.",
            {**common, "lookup_result": "unknown", "local_status": "pending_reconciliation"})
        add("reconciled-receipt", "Let the peer commit once and drop its response. " + boundary +
            "replay the event with authoritative lookup available. Match the operation key and "
            "check that the local receipt refers to the original peer record.",
            {**common, "lookup_result": "matched_by_key", "receipt_matches_peer_record": True,
             "local_status": "confirmed"})
    if contract["cached_reads"]:
        new_version = 2 if contract["correctable"] else 1
        new_value = contract["corrected_value"] if contract["correctable"] else value
        previous = "the initial record" if contract["correctable"] else "a missing record"
        action = "correct the same record" if contract["correctable"] else "create it"
        add("cached-read", "Warm the client cache with " + previous + ", delay a second old reply, "
            + action + ", and read through the client-facing query. Deliver the delayed reply and "
            "inspect the displayed value again.",
            {"cache_primed": True, "delayed_reply_delivered": True, "query_version": new_version,
             "query_value": new_value, "displayed_version_after_late_reply": new_version,
             "displayed_value_after_late_reply": new_value})
    return checks


def _grade(observations, plan_id, checks):
    if not isinstance(observations, dict):
        return ["observations must be an object containing plan_id, run_id and cases"]
    issues = []
    if observations.get("plan_id") != plan_id:
        issues.append("observations.plan_id does not match this plan")
    run_id = observations.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        issues.append("observations.run_id must identify the measured run")
    cases = observations.get("cases")
    if not isinstance(cases, dict):
        return issues + ["observations.cases must be an object keyed by check ID"]
    expected_ids = {check["id"] for check in checks}
    for unknown in sorted(cases.keys() - expected_ids):
        issues.append("Unexpected observation case: " + unknown)
    for check in checks:
        case_id = check["id"]
        if not isinstance(cases.get(case_id), dict):
            issues.append(case_id + ": missing measurements")
            continue
        measurements = cases[case_id]
        for extra in sorted(measurements.keys() - check["expected"].keys()):
            issues.append(case_id + "." + extra + ": unexpected measurement")
        for name, expected in check["expected"].items():
            if name not in measurements:
                issues.append(case_id + "." + name + ": missing measurement")
                continue
            actual = measurements[name]
            if type(actual) is not type(expected) or actual != expected:
                issues.append(case_id + "." + name + ": expected " + _canonical(expected))
    return issues


def run(data: dict) -> dict:
    """Check isolated single-record scenarios against logical versions starting at one."""
    contract = data.get("state_contract") if isinstance(data, dict) else None
    issues = _contract_issues(contract)
    if issues:
        return {"status": "blocked", "issues": issues}
    checks = _plan(contract)
    plan = {"schema_version": 1, "contract": contract, "checks": checks}
    plan_id = hashlib.sha256(_canonical(plan).encode("ascii")).hexdigest()
    result = {"status": "planned", "operation": contract["operation"], "plan_id": plan_id,
              "checks": checks}
    if "observations" in data:
        issues = _grade(data["observations"], plan_id, checks)
        result.update(status="blocked" if issues else "passed", issues=issues,
                      evidence_scope="submitted_measurements")
    return result
