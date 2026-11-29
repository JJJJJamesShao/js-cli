"""Reconcile named reviews and a behavioral check on one frozen change."""

import hashlib
import json
import re


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _hold(reason, **detail):
    return {"status": "blocked", "reason": reason, **detail}


def _file(path):
    return (_text(path) and not any(ord(char) < 32 for char in path)
            and not any(char in path for char in "\\:*?[]")
            and all(part not in ("", ".", "..") for part in path.split("/")))


def _observed(record, brief, sha, check, expected):
    return (isinstance(record, dict) and record.get("brief_id") == brief
            and record.get("sha") == sha and record.get("check") == check
            and record.get("status") == "passed" and record.get("expected") == expected
            and record.get("actual") == expected)


def run(data: dict) -> dict:
    review = data.get("change_review") if isinstance(data, dict) else None
    if not isinstance(review, dict):
        return _hold("missing_change_review")
    sha = review.get("candidate_sha")
    if not isinstance(sha, str) or not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", sha):
        return _hold("invalid_candidate_sha")
    paths = review.get("files")
    if (not isinstance(paths, list) or not paths or not all(_file(path) for path in paths)
            or len(set(paths)) != len(paths)):
        return _hold("need_distinct_repository_relative_files")
    fields = ("purpose", "check", "expected")
    missing = [key for key in fields if not _text(review.get(key))]
    if missing:
        return _hold("incomplete_review_brief", missing=missing)
    scope = {key: review[key] for key in (*fields, "candidate_sha")}
    scope["files"] = sorted(paths)
    brief = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
    if "evidence" not in review:
        return {
            "status": "planned", "decision": "collect_reviews", "brief_id": brief,
            "review_brief": scope,
            "next_steps": [
                "Send the same change and brief to two independent reviewers.",
                "Record each reviewer's covered files, completion and anchored findings.",
                "Test each disputed finding. For an accepted defect, fix it and re-review the new candidate.",
                "Record the behavioral check on the reviewed candidate.",
            ],
        }

    evidence = review["evidence"]
    if not isinstance(evidence, dict):
        return _hold("incomplete_review_evidence")
    reviews = evidence.get("reviews")
    if not isinstance(reviews, list) or len(reviews) < 2:
        return _hold("need_two_completed_reviews")
    names, findings = set(), {}
    for record in reviews:
        if (not isinstance(record, dict) or record.get("brief_id") != brief
                or record.get("sha") != sha or record.get("status") != "completed"
                or not _text(record.get("reviewer"))):
            return _hold("incomplete_or_stale_review")
        name = record["reviewer"].strip().casefold()
        if name in names:
            return _hold("need_distinct_reviewers")
        names.add(name)
        coverage = record.get("files")
        if (not isinstance(coverage, list) or not all(_file(path) for path in coverage)
                or sorted(coverage) != sorted(paths)):
            return _hold("incomplete_file_coverage", reviewer=name)
        issues = record.get("findings")
        if not isinstance(issues, list):
            return _hold("missing_findings_list", reviewer=name)
        for issue in issues:
            if not isinstance(issue, dict) or not all(_text(issue.get(key)) for key in
                                                      ("id", "trigger", "impact", "observation")):
                return _hold("incomplete_finding", reviewer=name)
            if (issue.get("file") not in paths or type(issue.get("line")) is not int
                    or issue["line"] < 1):
                return _hold("invalid_finding_location", finding=issue["id"])
            if issue["id"] in findings:
                return _hold("finding_ids_must_be_unique", finding=issue["id"])
            findings[issue["id"]] = issue

    dispositions = evidence.get("dispositions", [])
    if not isinstance(dispositions, list):
        return _hold("invalid_dispositions")
    closed = set()
    for item in dispositions:
        key = item.get("finding_id") if isinstance(item, dict) else None
        if not _text(key) or key not in findings or key in closed:
            return _hold("disposition_has_no_unique_finding")
        if item.get("resolution") != "disproved":
            return _hold("repair_requires_a_new_review", finding=key)
        observation = item.get("countercheck")
        expected = observation.get("expected") if isinstance(observation, dict) else None
        if (not _text(item.get("reason")) or not _text(expected)
                or not _observed(observation, brief, sha, key, expected)):
            return _hold("need_counterevidence_for_finding", finding=key)
        closed.add(key)
    if set(findings) != closed:
        return _hold("open_findings", findings=sorted(set(findings) - closed))
    if not _observed(evidence.get("verification"), brief, sha, review["check"], review["expected"]):
        return _hold("missing_or_conflicting_behavior_check")
    return {
        "status": "passed", "decision": "recorded_review_verified",
        "candidate_sha": sha, "brief_id": brief, "reviewers": sorted(names),
        "disproved_findings": sorted(closed), "evidence_scope": "submitted_observations",
    }
