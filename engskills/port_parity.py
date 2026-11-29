"""Plan and grade bounded iOS-to-Android behavioral parity checks."""

from .evidence_files import label, plan_hash, verify_file


EVIDENCE = {"ui": "screenshot", "navigation": "interaction_trace", "motion": "recording",
            "api": "protocol_trace", "platform": "device_trace", "asset": "render_capture"}
STRATEGIES = ("reuse", "reimplement", "substitute", "unresolved")


def _plan(contract):
    issues = []
    checks = []
    if not isinstance(contract, dict):
        return [], ["port_contract must be an object"]
    for field in ("scope", "ios_build", "android_build"):
        if not label(contract.get(field)):
            issues.append("Identify " + field + " in the contract")
    items = contract.get("items")
    if not isinstance(items, list) or not items:
        return [], issues + ["List at least one source behavior in items"]
    seen = set()
    for index, item in enumerate(items):
        where = "items[" + str(index) + "]"
        if not isinstance(item, dict):
            issues.append(where + " must be an object")
            continue
        for field in ("id", "source", "behavior", "expected", "fixture"):
            if not label(item.get(field)):
                issues.append(where + "." + field + " must identify the check")
        name = item.get("id")
        if label(name):
            if name in seen:
                issues.append(where + ": duplicate item " + name)
            seen.add(name)
        kind = item.get("kind")
        strategy = item.get("strategy")
        if not isinstance(kind, str) or kind not in EVIDENCE:
            issues.append(where + ": choose an evidence category from " + ", ".join(EVIDENCE))
            continue
        if strategy not in STRATEGIES:
            issues.append(where + ": choose one of " + ", ".join(STRATEGIES))
        check = {"id": name, "kind": kind, "strategy": strategy, "required_evidence": EVIDENCE[kind],
                 "source": item.get("source"), "behavior": item.get("behavior"),
                 "fixture": item.get("fixture"), "expected": item.get("expected")}
        if strategy == "substitute":
            if not label(item.get("difference")):
                issues.append(where + ": describe the visible platform difference")
            check["difference"] = item.get("difference")
            check["decision_ref"] = item.get("decision_ref")
        checks.append(check)
    return checks, issues


def _grade(contract, checks, receipt, plan_id):
    if not isinstance(receipt, dict) or receipt.get("plan_id") != plan_id:
        return ["Port receipt must belong to the current plan"]
    issues = []
    if not label(receipt.get("run_id")):
        issues.append("Identify the paired comparison run")
    comparisons = receipt.get("comparisons")
    if not isinstance(comparisons, dict):
        return issues + ["Supply comparisons keyed by item ID"]
    for extra in comparisons.keys() - {check["id"] for check in checks}:
        issues.append("Unknown comparison: " + extra)
    for check in checks:
        name = check["id"]
        if check["strategy"] == "unresolved":
            issues.append(name + ": resolve the port strategy")
        if check["strategy"] == "substitute" and not label(check.get("decision_ref")):
            issues.append(name + ": record the decision accepting the platform difference")
        pair = comparisons.get(name)
        if not isinstance(pair, dict):
            issues.append(name + ": missing paired observations")
            continue
        paths = set()
        for side in ("ios", "android"):
            where = name + "." + side
            try:
                _, point = verify_file(pair.get(side), read_json=True)
            except ValueError as exc:
                issues.append(where + ": " + str(exc))
                continue
            expected = {"item_id": name, "platform": side, "run_id": receipt.get("run_id"),
                        "build": contract[side + "_build"], "fixture": check["fixture"],
                        "evidence_kind": check["required_evidence"], "observed": check["expected"]}
            for field, value in expected.items():
                if point.get(field) != value:
                    issues.append(where + "." + field + ": expected " + str(value))
            try:
                path = verify_file(point.get("artifact"))
                if path in paths:
                    issues.append(name + ": record independent artifacts for the two platforms")
                paths.add(path)
            except ValueError as exc:
                issues.append(where + ": " + str(exc))
    return issues


def run(data: dict) -> dict:
    contract = data.get("port_contract") if isinstance(data, dict) else None
    checks, issues = _plan(contract)
    if issues:
        return {"status": "blocked", "issues": issues}
    plan_id = plan_hash(contract, "ios-android-port")
    pending = [c["id"] for c in checks if c["strategy"] == "unresolved" or
               (c["strategy"] == "substitute" and not label(c.get("decision_ref")))]
    result = {"status": "planned", "scope": contract["scope"], "plan_id": plan_id,
              "builds": {"ios": contract["ios_build"], "android": contract["android_build"]},
              "checks": checks, "pending_decisions": pending}
    if "port_receipt" in data:
        issues = _grade(contract, checks, data["port_receipt"], plan_id)
        result.update(status="blocked" if issues else "passed", issues=issues,
                      evidence_scope="declared_items_and_submitted_artifacts")
    return result
