---
name: repair-triage
description: Decide whether an observed check failure can go to its approved owner for a one-file repair.
---

# Repair triage

Use this skill when a specific acceptance check failed and you need to decide who owns the next change. The input is a record of previous checks; the CLI neither runs those checks nor applies a patch. Here, *public* means the reproduction can be shared with the person doing the repair. It does not imply publishing any data.

See [the synthetic input](../../../examples/repair.json) for a complete example. There are two top-level keys:

- `ownership` maps exact repository-relative file paths to owner names, supplied from an approved ownership list separately from the receipt.
- `failure_receipt` identifies one immutable `candidate_sha` (a full 40- or 64-digit hexadecimal digest), `check` and `file`. Optional `requested_files` must contain just that same file. A filename is a literal, slash-separated ASCII path; globs, absolute paths and traversal are rejected.

Each supplied `public`, `independent` or `archive` observation repeats the same digest, check and file, plus a `status`. The public observation also includes nonblank text for `expected` and `actual` (use descriptive text to represent an empty value). A recorded failure requires different values; a pass requires equal values. A timeout, error, skipped check, conflicting result, or receipt from another candidate keeps the decision on hold.

A reproduced failure yields `ready_for_scoped_repair` with a single owner and allowed file. The top-level status `passed` means the triage decision succeeded. After a repair, submit observations bound to the new digest. Only three mutually consistent passes produce `recorded_checks_passed`. It summarizes supplied evidence and does not confer release approval or attest that an artifact was inspected. SHA values and ownership assignments are bound by comparison, not authenticated by the CLI.
