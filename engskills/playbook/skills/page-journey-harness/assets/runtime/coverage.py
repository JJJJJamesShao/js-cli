#!/usr/bin/env python3
"""Gate page-journey evidence against an integrated, explicitly ready plan.

This does not decide whether product requirements or designs are ready. It only
accepts a plan already marked ready by the integration workflow, and verifies
the executed evidence. No app, test runner, or network access is performed.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re


def meaningful(value):
    """Reject empty values and unmistakable scaffolding, without a vocabulary."""
    if not isinstance(value, str) or not value.strip():
        return False
    text = value.strip()
    return not (re.search(r"\b(?:TODO|TBD|FIXME|PLACEHOLDER|REPLACE[_ -]?ME)\b", text, re.I)
                or re.fullmatch(r"(?:<[^>]+>|\{\{.*\}\}|\.{2,}|[-_?]+)", text)
                or text.casefold() in {"example", "sample", "示例", "待补充", "待填写", "占位", "未知"})


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def validate_plan(plan):
    errors = []
    if not isinstance(plan, dict):
        return ["plan must be a JSON object"]
    if type(plan.get("schema_version")) is not int or plan["schema_version"] != 1:
        errors.append("plan.schema_version must be integer 1")
    if plan.get("readiness_status") != "ready":
        errors.append("plan is not ready: semantic integration must finish before runtime use")
    journeys = plan.get("journeys")
    if not isinstance(journeys, list) or not journeys:
        return errors + ["plan.journeys must be a nonempty array of integrated journeys"]
    journey_ids, checkpoint_ids = [], []
    for index, journey in enumerate(journeys):
        label = f"plan.journeys[{index}]"
        if not isinstance(journey, dict):
            errors.append(f"{label} must be an object")
            continue
        if not meaningful(journey.get("id")):
            errors.append(f"{label}.id is empty or a placeholder")
        else:
            journey_ids.append(journey["id"])
        budget = journey.get("launch_budget")
        if not integer(budget, 1):
            errors.append(f"{label}.launch_budget must be a positive integer")
        elif budget > 1 and not meaningful(journey.get("isolation_reason")):
            errors.append(f"{label}: multiple launches require a concrete isolation_reason")
        checkpoints = journey.get("checkpoints")
        if not isinstance(checkpoints, list) or not checkpoints:
            errors.append(f"{label}.checkpoints must be a nonempty array")
            continue
        for point_index, point in enumerate(checkpoints):
            location = f"{label}.checkpoints[{point_index}]"
            if not isinstance(point, dict):
                errors.append(f"{location} must be an object")
                continue
            for field in ("id", "page"):
                if not meaningful(point.get(field)):
                    errors.append(f"{location}.{field} is empty or a placeholder")
            if meaningful(point.get("id")):
                checkpoint_ids.append(point["id"])
            for field in ("requirement_refs", "checks"):
                values = point.get(field)
                if (not isinstance(values, list) or not values
                        or not all(meaningful(value) for value in values)):
                    errors.append(f"{location}.{field} must contain concrete nonempty strings")
                elif len(values) != len(set(values)):
                    errors.append(f"{location}.{field} contains duplicates")
    for kind, identifiers in (("journey", journey_ids), ("checkpoint", checkpoint_ids)):
        duplicates = sorted(key for key, count in Counter(identifiers).items() if count > 1)
        if duplicates:
            errors.append(f"duplicate plan {kind} IDs: {', '.join(duplicates)}")
    return errors


def _failure_report(errors):
    return {"schema_version": 1, "result": "failed",
            "counts": {"expected_journeys": 0, "completed_journeys": 0,
                       "expected_checkpoints": 0, "passed_checkpoints": 0,
                       "unverified_checkpoints": 0},
            "completed_journeys": [], "passed_checkpoints": [],
            "unverified_checkpoints": [], "errors": errors}


def verify(plan, evidence):
    """Return diagnostics even on invalid input; absent evidence never passes."""
    errors = validate_plan(plan)
    if errors:
        return _failure_report(errors)
    expected = {journey["id"]: journey for journey in plan["journeys"]}
    point_owners = {point["id"]: journey["id"] for journey in plan["journeys"]
                    for point in journey["checkpoints"]}
    all_points = list(point_owners)
    passed_points, completed = [], []
    reasons = {point: "not executed" for point in all_points}
    integrity = True
    if not isinstance(evidence, dict):
        evidence = {}
        errors.append("evidence must be a JSON object")
        integrity = False
    if type(evidence.get("schema_version")) is not int or evidence.get("schema_version") != 1:
        errors.append("evidence.schema_version must be integer 1")
        integrity = False
    before, after = evidence.get("source_digest"), evidence.get("source_digest_after")
    if not meaningful(before) or not meaningful(after) or before != after:
        errors.append("source digests must be nonempty and identical; source was not frozen")
        integrity = False
    adapter_errors = evidence.get("adapter_errors", [])
    if not isinstance(adapter_errors, list) or not all(isinstance(item, str) for item in adapter_errors):
        errors.append("evidence.adapter_errors must be an array of strings")
        integrity = False
    elif adapter_errors:
        errors.extend("adapter: " + item for item in adapter_errors)
        integrity = False
    runner = evidence.get("runner")
    if not isinstance(runner, dict):
        runner = {}
        errors.append("evidence.runner must be an object")
    for field, wanted in (("exit_code", 0), ("total", len(expected)),
                          ("passed", len(expected)), ("failed", 0), ("skipped", 0)):
        value = runner.get(field)
        if not integer(value) or value != wanted:
            errors.append(f"runner.{field}: expected integer {wanted}, observed {value!r}")
    records = evidence.get("journeys")
    if not isinstance(records, list):
        records = []
        errors.append("evidence.journeys must be an array")
    counts = Counter(record.get("id") for record in records
                     if isinstance(record, dict) and isinstance(record.get("id"), str))
    for identifier, count in counts.items():
        if identifier not in expected:
            errors.append(f"unknown journey: {identifier}")
        if count > 1:
            errors.append(f"duplicate journey: {identifier}")
    global_point_counts = Counter(point.get("id") for record in records if isinstance(record, dict)
                                  and isinstance(record.get("checkpoints"), list)
                                  for point in record["checkpoints"] if isinstance(point, dict)
                                  and isinstance(point.get("id"), str))
    for identifier, count in global_point_counts.items():
        if identifier not in point_owners:
            errors.append(f"unknown checkpoint: {identifier}")
        if count > 1:
            errors.append(f"duplicate checkpoint: {identifier}")
    for index, record in enumerate(records):
        if not isinstance(record, dict) or not meaningful(record.get("id")):
            errors.append(f"evidence.journeys[{index}] must have a nonempty string id")
            continue
        identifier = record["id"]
        if identifier not in expected:
            continue
        journey = expected[identifier]
        journey_ok = counts[identifier] == 1
        status = record.get("status")
        if status != "passed":
            errors.append(f"journey {identifier}: status {status!r} is not passed")
            journey_ok = False
        launches = record.get("launch_count")
        launches_ok = integer(launches, 1) and launches <= journey["launch_budget"]
        if not launches_ok:
            errors.append(f"journey {identifier}: launch_count must be 1..{journey['launch_budget']}")
            journey_ok = False
        points = record.get("checkpoints")
        if not isinstance(points, list):
            points = []
            errors.append(f"journey {identifier}: checkpoints must be an array")
            journey_ok = False
        actual_ids = [point.get("id") if isinstance(point, dict) else None for point in points]
        required_ids = [point["id"] for point in journey["checkpoints"]]
        if actual_ids != required_ids:
            errors.append(f"journey {identifier}: checkpoint order/content does not match plan")
            journey_ok = False
        blocked = not integrity or counts[identifier] != 1 or not launches_ok
        for point_index, point in enumerate(points):
            if (not isinstance(point, dict) or not meaningful(point.get("id"))
                    or not isinstance(point.get("status"), str)):
                errors.append(f"journey {identifier}: malformed checkpoint at index {point_index}")
                blocked = True
                continue
            point_id = point["id"]
            if point_owners.get(point_id) != identifier:
                errors.append(f"checkpoint {point_id}: wrong journey owner {identifier}")
                blocked = True
                continue
            in_order = point_index < len(required_ids) and required_ids[point_index] == point_id
            valid = point["status"] == "passed" and global_point_counts[point_id] == 1 and in_order
            if point["status"] != "passed":
                errors.append(f"checkpoint {point_id}: status {point['status']!r} is not passed")
            if blocked or not valid:
                reasons[point_id] = "prior checkpoint or evidence integrity failed" if blocked else "checkpoint failed, duplicated, or out of order"
                blocked = True
            else:
                passed_points.append(point_id)
                reasons.pop(point_id, None)
        if journey_ok and not blocked and len(points) == len(required_ids):
            completed.append(identifier)
    for identifier in expected:
        if identifier not in counts:
            errors.append(f"missing journey: {identifier}")
    for point_id in all_points:
        if point_id not in passed_points:
            errors.append(f"unverified checkpoint: {point_id}")
    # Source/adapter integrity failures invalidate all claims, including any
    # passing checkpoints from an otherwise green runner.
    if not integrity:
        passed_points, completed = [], []
        reasons = {point: "source or adapter integrity failed" for point in all_points}
    unverified = [{"id": point, "journey": point_owners[point], "reason": reasons.get(point, "unverified")}
                  for point in all_points if point not in passed_points]
    return {"schema_version": 1, "result": "passed" if not errors else "failed",
            "source_digest": before, "source_digest_after": after,
            "counts": {"expected_journeys": len(expected), "completed_journeys": len(completed),
                       "expected_checkpoints": len(all_points), "passed_checkpoints": len(passed_points),
                       "unverified_checkpoints": len(unverified)},
            "completed_journeys": completed, "passed_checkpoints": passed_points,
            "unverified_checkpoints": unverified, "errors": errors}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_report(path, report):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        report = verify(read_json(args.plan), read_json(args.evidence))
    except (OSError, ValueError, RecursionError) as error:
        report = _failure_report([f"input error: {error}"])
    try:
        write_report(args.output, report)
    except OSError as error:
        parser.exit(1, f"cannot write failure/coverage report: {error}\n")
    print(json.dumps({"result": report["result"], "counts": report["counts"]}, ensure_ascii=False))
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
