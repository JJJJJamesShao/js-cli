---
name: state-write-acceptance
description: Plan acceptance checks for a state-changing operation or grade recorded measurements of retry, correction, concurrent requests, restart, reconciliation and cached reads.
---

Use this skill when the question is what state survived a write or replay. If a single action calls an external service, count effects at that peer as well as requests made to it.

## Supply a write contract

Give the CLI a JSON object with a `state_contract` key. The following synthetic contract describes an inventory reservation.

```json
{
  "state_contract": {
    "operation": "reserve inventory units",
    "persistent": true,
    "correctable": true,
    "external_effect": true,
    "cached_reads": true,
    "initial_value": 8,
    "corrected_value": 6
  }
}
```

Name the operation, provide an initial scalar value, and declare all four boolean capabilities. Supply a different scalar `corrected_value` only for a correctable operation. Use one isolated record per check and a logical version counter starting at one. If the system uses opaque versions, map them to the observed sequence in your test adapter. For external effects, normalize outcomes to `pending_reconciliation` (authoritative lookup unavailable) or `confirmed` (matched by operation key).

## Verify the behavior

1. Run the CLI on the contract. A `planned` result contains a `plan_id` and check-specific procedures, measurements and expectations. Select an isolated test fixture, particularly for writes to peers.
2. Exercise each procedure using your system's own adapter. Record counter values, versions, observed user-facing values and peer evidence as specified by each check. Keep a source run ID and its raw traces. A historical command receipt describes that command; perform a fresh read to measure current state.
3. To grade the run, pass the same contract and add a top-level `observations` object. Put the exact plan digest in `plan_id`, a nonempty run identifier in `run_id`, and a map from every check ID to its measured fields in `cases`. An example shape for the `replay` case is shown below. Use the checks returned by your plan for the complete set. Boolean, numeric and string types are significant.

```json
{
  "replay": {
    "submissions": 2,
    "distinct_request_keys": 1,
    "committed_effects": 1,
    "record_count": 1,
    "current_version": 1,
    "current_value": 8
  }
}
```

The skill grades submitted measurements offline. `passed` means every required observation matched for that plan, with scope `submitted_measurements`. Preserve the original test evidence to support that claim; the CLI does not contact the service or attest the origin of a run. A missing or mismatching observation produces `blocked` and identifies the affected field.
