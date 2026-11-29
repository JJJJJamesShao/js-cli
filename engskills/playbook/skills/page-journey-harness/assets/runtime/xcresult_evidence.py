#!/usr/bin/env python3
"""Adapt xcresulttool summary/exported attachments to coverage.py evidence.

Reads only existing local exports. Attachment ownership and timestamps come
from xcresulttool's manifest; payloads cannot choose their owning XCTest.
Source digests and the actual xcodebuild exit code are supplied by the caller.
"""
import argparse
from collections import defaultdict
import importlib.util
import json
import math
from pathlib import Path

_spec = importlib.util.spec_from_file_location("_page_journey_coverage", Path(__file__).with_name("coverage.py"))
_coverage = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_coverage)
meaningful, read_json = _coverage.meaningful, _coverage.read_json
write_report, integer = _coverage.write_report, _coverage.integer


def _records(directory):
    directory = Path(directory)
    errors, records = [], []
    manifests = sorted(directory.rglob("manifest.json")) if directory.is_dir() else []
    if not manifests:
        return [], ["no xcresult exported attachment manifest"]
    for manifest in manifests:
        try:
            groups = read_json(manifest)
            if not isinstance(groups, list):
                raise ValueError("manifest must be an array")
            for group in groups:
                if not isinstance(group, dict) or not meaningful(group.get("testIdentifier")):
                    raise ValueError("manifest group lacks testIdentifier")
                owner = group["testIdentifier"].removesuffix("()")
                attachments = group.get("attachments")
                if not isinstance(attachments, list):
                    raise ValueError("manifest attachments must be an array")
                for attachment in attachments:
                    if not isinstance(attachment, dict):
                        raise ValueError("manifest attachment must be an object")
                    name = attachment.get("suggestedHumanReadableName", "")
                    if not isinstance(name, str) or not name.startswith(("harness-checkpoint-", "harness-journey-")):
                        continue
                    try:
                        filename = attachment.get("exportedFileName")
                        if not meaningful(filename):
                            raise ValueError("missing exportedFileName")
                        path = manifest.parent / filename
                        if not path.resolve().is_relative_to(directory.resolve()):
                            raise ValueError("attachment escapes export directory")
                        payload = read_json(path)
                        if not isinstance(payload, dict):
                            raise ValueError("harness payload must be an object")
                        if type(payload.get("schema_version")) is not int or payload["schema_version"] != 1:
                            raise ValueError("harness schema_version must be integer 1")
                        if payload.get("journey") != owner:
                            errors.append(f"{name}: claimed journey does not match xcresult owner {owner}")
                        kind = "checkpoint" if name.startswith("harness-checkpoint-") else "journey"
                        if kind == "checkpoint" and not meaningful(payload.get("checkpoint_id")):
                            raise ValueError("checkpoint_id must be a concrete string")
                        if kind == "checkpoint":
                            prefix = "harness-checkpoint-" + payload["checkpoint_id"]
                            suffix = name.removeprefix(prefix) if name.startswith(prefix) else None
                            if suffix is None or (suffix and suffix[0] not in "_."):
                                errors.append(f"{name}: attachment name and checkpoint_id disagree")
                        if kind == "journey" and (not isinstance(payload.get("checkpoint_ids"), list)
                                or not all(meaningful(value) for value in payload["checkpoint_ids"])):
                            raise ValueError("checkpoint_ids must be an array of strings")
                        if (not isinstance(payload.get("status"), str)
                                or payload["status"] not in {"passed", "failed", "skipped", "unverified"}):
                            errors.append(f"{name}: invalid status")
                            payload["status"] = "failed"
                        if not integer(payload.get("launch_count"), 1):
                            errors.append(f"{name}: invalid launch_count")
                        timestamp = attachment.get("timestamp")
                        if type(timestamp) not in (int, float) or not math.isfinite(timestamp):
                            errors.append(f"{name}: missing/invalid xcresult timestamp")
                            timestamp = len(records)
                        if attachment.get("isAssociatedWithFailure") is not False:
                            errors.append(f"{name}: failure-associated or unknown failure association")
                            payload["status"] = "failed"
                        records.append({"owner": owner, "kind": kind, "payload": payload,
                                        "timestamp": timestamp, "file": str(path.relative_to(directory))})
                    except (OSError, ValueError, RecursionError) as error:
                        errors.append(f"{name}: unreadable or invalid harness attachment: {error}")
        except (OSError, ValueError, RecursionError) as error:
            errors.append(f"{manifest.name}: invalid xcresult manifest: {error}")
    return records, errors


def adapt(summary, directory, source_digest, source_digest_after, runner_exit_code):
    records, errors = _records(directory)
    if not isinstance(summary, dict):
        summary = {}
        errors.append("xcresult summary must be an object")
    runner = {"exit_code": runner_exit_code}
    for target, source in (("total", "totalTestCount"), ("passed", "passedTests"),
                           ("failed", "failedTests"), ("skipped", "skippedTests")):
        runner[target] = summary.get(source)
        if not integer(runner[target]):
            errors.append(f"xcresult summary {source} must be a nonnegative integer")
    if summary.get("result") != "Passed":
        # A failed runner is expected to reject the coverage gate. Keep the
        # actual exit code and prior completed checkpoint evidence for diagnosis.
        if runner_exit_code == 0:
            errors.append("xcresult did not pass despite zero runner exit code")
    if summary.get("result") == "Passed" and (runner["failed"] != 0 or runner["skipped"] != 0
            or runner["total"] != runner["passed"]):
        errors.append("xcresult Passed summary conflicts with executed test counts")
    if not integer(summary.get("expectedFailures")) or summary["expectedFailures"] != 0:
        errors.append("xcresult expectedFailures must be zero")
    if not integer(runner_exit_code):
        errors.append("actual runner exit code must be a nonnegative integer")
    by_owner = defaultdict(list)
    for record in records:
        by_owner[record["owner"]].append(record)
    journeys = []
    for owner, owned in by_owner.items():
        owned.sort(key=lambda record: record["timestamp"])
        checkpoints = [record for record in owned if record["kind"] == "checkpoint"]
        completions = [record for record in owned if record["kind"] == "journey"]
        actual_passed = [record["payload"]["checkpoint_id"] for record in checkpoints
                         if record["payload"]["status"] == "passed"]
        launch_values = [record["payload"].get("launch_count") for record in owned]
        valid_launches = [value for value in launch_values if integer(value, 1)]
        if any(after < before for before, after in zip(valid_launches, valid_launches[1:])):
            errors.append(f"{owner}: launch counts decrease across timestamp-ordered attachments")
        launches = max(valid_launches) if valid_launches else None
        if not completions:
            errors.append(f"{owner}: missing journey completion attachment")
        if len(completions) > 1:
            errors.append(f"{owner}: duplicate journey completion attachments")
        for completion in completions or [None]:
            status = completion["payload"]["status"] if completion else "unverified"
            if completion:
                if completion["payload"].get("launch_count") != launches:
                    errors.append(f"{owner}: completion launch_count differs from maximum observed count")
                if completion["payload"]["checkpoint_ids"] != actual_passed:
                    errors.append(f"{owner}: completion IDs disagree with actual successful checkpoint order")
                if any(record["timestamp"] > completion["timestamp"] for record in checkpoints):
                    errors.append(f"{owner}: checkpoint timestamp is after journey completion")
            # Preserve every duplicate checkpoint and completion; the generic
            # gate must see them rather than a dictionary silently deduplicating.
            journeys.append({"id": owner, "status": status, "launch_count": launches,
                             "checkpoints": [{"id": record["payload"]["checkpoint_id"],
                                              "status": record["payload"]["status"]}
                                             for record in checkpoints]})
    return {"schema_version": 1, "source_digest": source_digest,
            "source_digest_after": source_digest_after, "runner": runner,
            "journeys": journeys, "adapter_errors": errors,
            "provenance": {"format": "xcresulttool exported attachments + test-results summary",
                           "attachment_count": len(records)}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", required=True)
    parser.add_argument("--attachments", required=True)
    parser.add_argument("--source-digest", required=True)
    parser.add_argument("--source-digest-after", required=True)
    parser.add_argument("--runner-exit-code", type=int, required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        evidence = adapt(read_json(args.summary), args.attachments, args.source_digest,
                         args.source_digest_after, args.runner_exit_code)
    except (OSError, ValueError, RecursionError) as error:
        evidence = {"schema_version": 1, "source_digest": args.source_digest,
                    "source_digest_after": args.source_digest_after,
                    "runner": {"exit_code": args.runner_exit_code}, "journeys": [],
                    "adapter_errors": [f"input error: {error}"]}
    try:
        write_report(args.output, evidence)
    except OSError as error:
        parser.exit(1, f"cannot write evidence: {error}\n")
    ok = not evidence["adapter_errors"] and args.runner_exit_code == 0
    print(json.dumps({"result": "passed" if ok else "failed",
                      "journeys": len(evidence["journeys"]), "errors": evidence["adapter_errors"]}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
