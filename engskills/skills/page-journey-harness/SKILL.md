---
name: page-journey-harness
description: Plan ordered UI checkpoints by page journey and audit project runner evidence for coverage, omissions, launch budget and source drift.
---

# Page journey coverage

Group assertions that share a starting fixture into one user journey. Restore state through ordinary page actions. Give an incompatible fixture or a process-restart scenario its own independent journey. Map existing assertions to checkpoints so consolidating launches preserves the original behavior coverage.

Supply `journey_contract` with `scope`, `source_digest` (lowercase SHA-256 of the project’s frozen app, tests and relevant specs), `environments`, `readiness` and `journeys`. For each of `requirements`, `design`, `development` and `testing` in readiness, include a source `ref` and a concrete `constraint` from the project. Review the contents of the referenced sources. In each journey declare its unique `id`, independent `start_state`, `launch_budget` (default 1) and ordered `checkpoints`. A budget above one needs an `isolation_reason`. Each checkpoint carries a globally unique `id`, a `page`, an observable `assertion` and nonempty `requirement_refs`.

Run `js-cli "page journey harness" -i examples/journey.json`. A contract alone returns a plan and its `plan_id`. The example plans a synthetic library flow. Bind the returned plan to the project’s existing runner. For XCTest, extract results and actual attachment ownership from the same xcresult. Other runners can normalize their own reports using the contract below.

## Grade a run

1. Freeze the scope before the run. Save the raw result from the runner and capture the source digest again afterward. Keep failed and skipped results. Generate normalized rows from actual events, including failure diagnostics. Only add a checkpoint row when the runner reached it.
2. Create one normalized JSON report per environment, with `run_id`, `plan_id`, `environment`, `source_before`, `source_after`, `adapter_errors` (an array), and `runner_artifact`. Set `runner` to integer `exit_code`, `total`, `passed`, `failed` and `skipped` from the runner summary for the selected journeys. Both source digests must match the planned snapshot.
3. Under `journeys`, place the rows under their actual owning test. Each row records `id`, `status`, `launch_count` and ordered `checkpoints`. A checkpoint row contains `id`, `status` and `launch` (observed launch ordinal starting at one). Journey order is independent. A failed or missing checkpoint leaves its successors uncovered.
4. From the project directory, submit the original contract plus `journey_receipts`, an object mapping every environment to its normalized report file. All references, including `runner_artifact`, use a project-relative `path` and lowercase `sha256`. Preserve the raw result as a separate regular file. For a result bundle, archive it first or retain the toolchain’s exported raw result file.

An abbreviated receipt for one environment looks like this. Include the unchanged contract alongside it.

```json
{"journey_receipts":{"compact-phone":{"path":"results/phone-report.json","sha256":"<file digest>"}}}
```

The CLI reads and hashes the supplied evidence, checks result ownership, order, launch counts and source identity, and lists covered and uncovered points for each environment. A passing review applies to the declared environments and the submitted reports. The project owns runner invocation, evidence adapter accuracy and artifact retention. After a failure, keep the original run and use a new run ID for a subsequent attempt.
