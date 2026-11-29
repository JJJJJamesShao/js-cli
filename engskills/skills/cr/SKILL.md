---
name: cr
description: Plan a scoped code review and reconcile independent review records, anchored findings and a behavioral check for one frozen change.
---

# Review a change

Use this workflow to evaluate a proposed revision. Start from the files and behavior under review. If the starting point is a reported product symptom without a known cause, use `bug-triage-fix`. An acceptance failure whose approved file owner is needed can use `repair-triage`.

Run `js-cli -i examples/review.json`. Under `change_review`, supply a full lowercase hexadecimal `candidate_sha` (40 or 64 characters), the `purpose`, exact repository-relative `files`, a named behavioral `check` and its `expected` observation as a string. With a complete brief the CLI returns a plan and a `brief_id`. The brief includes the revision, complete file set and acceptance criterion. File order does not affect the ID.

## Carry out the review

1. Give two independent reviewers the same diff and brief. Each reads the changed files and reports concrete behavior defects with a trigger, effect, file and line. Each explicitly records completion and coverage even when there are zero findings.
2. Reconcile findings against the current change. For a disputed finding, record the counterexample that tested it. An accepted defect needs a fix and a new round bound to the updated revision.
3. Run the agreed behavioral check on the reviewed candidate, and capture the actual observation.

Add an `evidence` object to the original `change_review` to check the results:

| Field | Recorded value |
| --- | --- |
| `reviews` | At least two distinct named reviewers. Each record includes `reviewer`, `brief_id`, candidate `sha`, `status: "completed"`, exact covered `files` and a `findings` list. |
| Each finding | A unique `id` (e.g. `a-1`), in-scope `file`, positive integer `line`, `trigger`, `impact`, and `observation`. Give separate reports separate IDs, including when they describe the same behavior. |
| `dispositions` | For each disproved finding, record `finding_id`, `resolution: "disproved"`, a `reason` and a passing `countercheck` whose check name is that finding ID. Unresolved findings block closure. |
| `verification` | A passing observation of the behavioral check named in the brief. |

Both observation types use `brief_id`, candidate `sha`, `check`, `status`, `expected`, and `actual`. The observed value must equal the recorded expectation. A timeout, partial review, missing evidence or revision mismatch holds the decision. A pass reports consistent caller-supplied evidence. The CLI does not read the diff, run tests, invoke reviewers or authenticate their independence.
