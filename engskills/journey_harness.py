"""Generate journey coverage plans and reconcile normalized project runner evidence."""

from .evidence_files import label, plan_hash, sha256_id, verify_file


def _strings(value):
    return isinstance(value, list) and bool(value) and all(label(item) for item in value)


def _plan(contract):
    issues = []
    if not isinstance(contract, dict):
        return ["journey_contract must be an object"]
    if not label(contract.get("scope")) or not sha256_id(contract.get("source_digest")):
        issues.append("Identify the scope and the SHA-256 of the frozen input snapshot")
    envs = contract.get("environments")
    if not _strings(envs) or len(envs) != len(set(envs)):
        issues.append("List distinct target environments")
    reviewed = contract.get("readiness")
    for role in ("requirements", "design", "development", "testing"):
        item = reviewed.get(role) if isinstance(reviewed, dict) else None
        if not isinstance(item, dict) or not label(item.get("ref")) or not label(item.get("constraint")):
            issues.append("Record the reviewed " + role + " source and its applicable constraint")
    journeys = contract.get("journeys")
    if not isinstance(journeys, list) or not journeys:
        return issues + ["Define at least one journey"]
    journey_ids = set()
    checkpoint_ids = set()
    for journey in journeys:
        if not isinstance(journey, dict):
            issues.append("Each journey must be an object")
            continue
        name = journey.get("id")
        if not label(name) or name in journey_ids:
            issues.append("Give each journey a unique ID")
            continue
        journey_ids.add(name)
        if not label(journey.get("start_state")):
            issues.append(name + ": define its independent starting fixture")
        budget = journey.get("launch_budget", 1)
        if type(budget) is not int or budget < 1:
            issues.append(name + ": launch_budget must be a positive integer")
        elif budget > 1 and not label(journey.get("isolation_reason")):
            issues.append(name + ": explain the behavior that requires a fresh launch")
        points = journey.get("checkpoints")
        if not isinstance(points, list) or not points:
            issues.append(name + ": define ordered checkpoints")
            continue
        for point in points:
            if not isinstance(point, dict):
                issues.append(name + ": every checkpoint needs its own assertion")
                continue
            pid = point.get("id")
            if not label(pid) or pid in checkpoint_ids:
                issues.append(name + ": give each checkpoint a globally unique ID")
                continue
            checkpoint_ids.add(pid)
            if not (label(point.get("page")) and label(point.get("assertion"))
                    and _strings(point.get("requirement_refs"))):
                issues.append(pid + ": bind the page and an observable assertion to requirement refs")
    return issues


def _execution(journey, actual):
    """Count only the observed in-order prefix before the first missing or failed checkpoint."""
    name = journey["id"]
    expected = [point["id"] for point in journey["checkpoints"]]
    if not isinstance(actual, dict):
        return [], [name + ": missing runner journey"]
    issues = []
    if actual.get("status") != "passed":
        issues.append(name + ": runner journey did not pass")
    launches = actual.get("launch_count")
    if type(launches) is not int or not 1 <= launches <= journey.get("launch_budget", 1):
        return [], issues + [name + ": observed launches missing or outside budget"]
    points = actual.get("checkpoints")
    if not isinstance(points, list):
        return [], issues + [name + ": missing ordered checkpoint observations"]
    covered = []
    prior_launch = 0
    for index, pid in enumerate(expected):
        point = points[index] if index < len(points) else None
        if not isinstance(point, dict) or point.get("id") != pid or point.get("status") != "passed":
            issues.append(name + ": expected a passing checkpoint at " + pid)
            break
        launch = point.get("launch")
        if type(launch) is not int or not 1 <= launch <= launches or launch < prior_launch:
            issues.append(pid + ": invalid observed launch sequence")
            break
        prior_launch = launch
        covered.append(pid)
    if len(points) > len(expected):
        return [], issues + [name + ": unexpected or repeated checkpoint"]
    if len(covered) == len(expected) and prior_launch != launches:
        return [], issues + [name + ": final launch count disagrees with the last checkpoint"]
    return covered, issues


def _environment(contract, plan_id, env, ref, runs):
    issues = []
    try:
        normalized_path, report = verify_file(ref, read_json=True)
        raw = verify_file(report.get("runner_artifact"))
        if raw == normalized_path:
            return [], ["Keep the raw runner result separate from the normalized report"]
    except ValueError as exc:
        return [], [str(exc)]
    run_id = report.get("run_id")
    if not label(run_id) or run_id in runs:
        return [], ["Supply a distinct run_id for each environment"]
    runs.add(run_id)
    if report.get("environment") != env or report.get("plan_id") != plan_id:
        return [], ["Report belongs to another environment or plan"]
    digest = contract["source_digest"]
    if report.get("source_before") != digest or report.get("source_after") != digest:
        return [], ["Source differs from the frozen contract or changed during the run"]
    if report.get("adapter_errors") != []:
        return [], ["Adapter must report an empty adapter_errors list for complete evidence"]
    runner = report.get("runner")
    count = len(contract["journeys"])
    expected = {"exit_code": 0, "total": count, "passed": count, "skipped": 0, "failed": 0}
    for field, value in expected.items():
        if not isinstance(runner, dict) or type(runner.get(field)) is not int or runner[field] != value:
            issues.append("Runner summary must record " + field + "=" + str(value))
    rows = report.get("journeys")
    if not isinstance(rows, list):
        return [], issues + ["Missing runner journeys"]
    by_id = {}
    valid_ids = {journey["id"] for journey in contract["journeys"]}
    for row in rows:
        name = row.get("id") if isinstance(row, dict) else None
        if not label(name) or name not in valid_ids or name in by_id:
            return [], issues + ["Unknown, missing or duplicate runner journey ID"]
        by_id[name] = row
    covered = []
    for journey in contract["journeys"]:
        passed, problems = _execution(journey, by_id.get(journey["id"]))
        covered.extend(passed)
        issues.extend(problems)
    return covered, issues


def run(data: dict) -> dict:
    contract = data.get("journey_contract") if isinstance(data, dict) else None
    issues = _plan(contract)
    if issues:
        return {"status": "blocked", "issues": issues}
    plan_id = plan_hash(contract, "page-journey-harness")
    journeys = contract["journeys"]
    result = {"status": "planned", "scope": contract["scope"], "plan_id": plan_id,
              "environments": contract["environments"], "journeys": journeys}
    if "journey_receipts" not in data:
        return result
    receipts = data["journey_receipts"]
    coverage = {}
    required = [point["id"] for j in journeys for point in j["checkpoints"]]
    if not isinstance(receipts, dict):
        receipts = {}
        issues.append("Supply environment-keyed file references in journey_receipts")
    for unknown in receipts.keys() - set(contract["environments"]):
        issues.append("Unexpected environment: " + unknown)
    runs = set()
    for env in contract["environments"]:
        covered, problems = _environment(contract, plan_id, env, receipts.get(env), runs)
        observed = set(covered)
        coverage[env] = {"covered": covered, "uncovered": [p for p in required if p not in observed]}
        issues.extend(env + ": " + problem for problem in problems)
    result.update(status="blocked" if issues else "passed", issues=issues, coverage=coverage,
                  evidence_scope="declared_environments_and_submitted_runner_reports")
    return result
