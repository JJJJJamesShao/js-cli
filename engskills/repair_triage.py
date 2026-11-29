"""Decide the next step from supplied failure receipts. Does not run a verifier."""

import re


_DIGEST = re.compile(r"(?:[a-fA-F0-9]{40}|[a-fA-F0-9]{64})")
_SEGMENT = re.compile(r"[A-Za-z0-9_.-]+")
_STAGES = ("public", "independent", "archive")
_STATUSES = ("passed", "failed", "timeout", "error", "skipped")


def _is_text(value):
    return isinstance(value, str) and bool(value.strip())


def _exact_file(value):
    if not _is_text(value):
        return False
    return all(
        part.casefold() not in {".", "..", ".git", ".gitmodules"} and _SEGMENT.fullmatch(part)
        for part in value.split("/")
    )


def _hold(reason, **detail):
    return {"status": "blocked", "decision": "hold", "reason": reason, **detail}


def run(data: dict) -> dict:
    """Bind each observation to one candidate and check, then triage its scope."""
    receipt = data.get("failure_receipt") if isinstance(data, dict) else None
    if not isinstance(receipt, dict):
        return _hold("missing_failure_receipt")

    digest = receipt.get("candidate_sha")
    if not _is_text(digest) or not _DIGEST.fullmatch(digest):
        return _hold("invalid_candidate_sha")
    check = receipt.get("check")
    if not _is_text(check):
        return _hold("missing_check")
    path = receipt.get("file")
    if not _exact_file(path) or receipt.get("requested_files", [path]) != [path]:
        return _hold("scope_must_be_one_exact_file")

    ownership = data.get("ownership")
    owner = ownership.get(path) if isinstance(ownership, dict) else None
    if not _is_text(owner):
        return _hold("missing_approved_owner", file=path)

    states = {}
    for stage in _STAGES:
        if stage not in receipt:
            continue
        observation = receipt[stage]
        if not isinstance(observation, dict):
            return _hold("malformed_observation", stage=stage)
        observed_sha = observation.get("candidate_sha")
        if not isinstance(observed_sha, str) or observed_sha.lower() != digest.lower():
            return _hold("candidate_mismatch", stage=stage)
        if observation.get("check") != check or observation.get("file") != path:
            return _hold("observation_scope_mismatch", stage=stage)
        status = observation.get("status")
        if status not in _STATUSES:
            return _hold("unknown_observation_status", stage=stage)
        if status not in ("failed", "passed"):
            return _hold("observation_inconclusive", stage=stage, observed_status=status)
        if stage == "public":
            expected = observation.get("expected")
            actual = observation.get("actual")
            if not _is_text(expected) or not _is_text(actual):
                return _hold("missing_public_comparison")
            if (status == "passed") != (expected == actual):
                return _hold("public_status_disagrees_with_observation")
        states[stage] = status

    if "public" not in states:
        return _hold("needs_public_reproduction")
    if len(set(states.values())) > 1:
        return _hold("observations_disagree", recorded=states)
    evidence = {"candidate_sha": digest.lower(), "check": check, "recorded": states}
    if states["public"] == "failed":
        return {
            "status": "passed",
            "decision": "ready_for_scoped_repair",
            "owner": owner,
            "allowed_files": [path],
            **evidence,
        }
    for stage in ("independent", "archive"):
        if stage not in states:
            return _hold("missing_verification_stage", stage=stage, **evidence)
    return {"status": "passed", "decision": "recorded_checks_passed", **evidence}
