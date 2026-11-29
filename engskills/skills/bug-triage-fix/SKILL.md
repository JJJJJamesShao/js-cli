---
name: bug-triage-fix
description: Plan a reproducible defect investigation, then compare diagnosis, repair and regression evidence for the same case.
---

# Investigate a reported defect

Start with a user-visible failure, its environment, and the rule that defines the expected behavior. The CLI freezes the report, produces investigation steps, and can later compare observations. It only evaluates supplied records. A case with an already reproduced acceptance failure and an approved single-file repair owner can go directly to `repair-triage`.

Run `js-cli -i examples/bug.json` for a synthetic investigation. Its `bug_report` provides an exact `case_id`, `environment`, nonempty ordered `steps`, `expected_basis`, `actual`, `expected`, and a separately named `regression_check` with its `regression_expected` result. Use human-readable strings for observed values. A complete report without evidence produces a plan and a `scope_id`. Changing any case detail creates a different scope.

## Collect evidence

1. On the baseline revision, replay the steps in the recorded environment. Give two independent investigators the same scope and source snapshot. Ask each where the first observable deviation occurs and which observation supports that conclusion.
2. Choose the supported diagnosis. Use a probe that could distinguish it from another explanation, record what happened and name the owner. Limit the change to what addresses that cause.
3. On the new candidate, replay the original case and the neighboring case that the fix must preserve.

To have the CLI check these records, add an `evidence` object inside the same `bug_report`. Its fields are:

| Field | Recorded value |
| --- | --- |
| `scope_id`, `baseline_sha`, `candidate_sha` | Plan ID and two distinct full lowercase hex Git or artifact digests (40 or 64 characters). |
| `diagnoses` | At least two objects with distinct `analyst` names, `scope_id`, baseline `sha`, `status: "completed"`, a proposed `cause` and a concrete `observation`. |
| `decision` | An existing `chosen_analyst`, `owner`, discriminating `probe`, observed `result`, and description of the resulting `change`. |
| `checks` | Three objects named `before`, `after`, and `regression`. Each contains `scope_id`, `sha`, `check`, `status`, `expected`, and `actual`. |

For the first two checks, use the case ID as the check name. The baseline must record `failed` and the original actual result. The candidate must record `passed` and the specified expected result. The third check names the regression case and records its expected and equal actual value on the same candidate. A missing record, timeout, stale revision or mismatch holds the case. A passing decision describes consistency of the submitted observations. Investigators and test runs are supplied by the caller.
