---
name: prd-ui-handoff
description: Convert inventoried product requirements and approved HTML storyboard states into a traceable native UI implementation matrix. Check component mappings, actions, recovery paths, API evidence and target runner receipts.
---

# PRD and storyboard to native UI

Pick a complete journey with an entry, transition, result and meaningful recovery case. Read the PRD, capture visual references at their revisions and inventory the controls. Where a storyboard is unsigned, settle the visual decision before marking it approved. A screenshot shows hierarchy and appearance. Establish data reads, writes, navigation and error handling from requirements and API contracts. Identify shared shells, bars, scrolling containers, reusable inputs and feedback, then give each a native counterpart and adaptation. This skill accepts the resulting inventory as JSON.

## Prepare the handoff

The example in `examples/handoff.json` maps a room reservation through Android confirmation and pending-result recovery. Use the top-level JSON key `ui_handoff`.

| Field | Contents |
| --- | --- |
| `platform`, `baseline`, `entry_state` | Target platform, target implementation revision and the user's real entry state ID. |
| `sources` | Objects with distinct `id`, `kind`, `locator`, `revision` and optional boolean `approved`. Approved `prd` supports requirements, `demo` or `screenshot` supports visible states, and `api` supports remote operations. Additional proposal or fixture sources may be recorded for context. |
| `components` | Distinct `id`, target `native` control and concrete `adaptation`, such as insets, font scaling, navigation, keyboard or accessibility. |
| `states` | Distinct `id`, a visual `source` ID and nonempty `components` references. Give tabs, sheets and materially different states their own IDs. |
| `requirements` | Distinct acceptance `id`, PRD `source` ID and observable `checkpoint`. Each must be mapped to at least one action. |
| `actions` | Distinct `id`, origin `from`, success destination `to`, visible `component`, `trigger`, `precondition`, `mode`, `requirements` IDs and a `platform_check`. Use actions for taps, navigation, back, cancel, scroll or lifecycle triggers as appropriate. |

Actions have three modes. A `local` action updates local UI or navigation. A remote `read` also needs an approved API source ID as `contract` and an `on_failure` state. A remote `write` additionally needs the authoritative `receipt` description, a separate `on_unknown` state and `reconcile_with` referencing a read action from that state. The recovery action confirms the same successful destination and retains the pending state when its lookup fails. Identify the original request, actor and object in the underlying contract. This version handles remote writes with queryable receipts. For manual-only reconciliation, keep that slice pending until its recovery contract can be represented.

An approved `demo` can include an optional inline `html` fragment. Annotate regions with `data-state`, visible controls with `data-component`, and actions with `data-action` on the control or a descendant. The static parser compares the state membership, control and action triples against the matrix and reports missing or extra markers. Include all inventoried states for that source. For screenshots or a dynamic storyboard, supply the inspected inventory. Raster interpretation and script execution are upstream adapter responsibilities.

## Review the matrix and bind evidence

The handler returns one matrix row per action/acceptance pair, carrying source revisions, visible component IDs, native mapping, trigger, guard, data operation and contract, success/failure/recovery paths, platform condition and checkpoint. A structurally complete handoff returns `planned`. Unknown references, unreachable states, a missing PRD checkpoint, unapproved sources and invalid recovery actions return `blocked`.

To check a target run, supply `receipts` as an array with exactly one row per matrix pair. Include its `action`, `acceptance`, `checkpoint`, `check_sha256` as printed in the original plan, matching `baseline` and `platform`, nonempty `run_id`, `observed` and `evidence`, and boolean `passed`. Record the actual observation from the native runner. If a mapped check or approved revision changes, collect new evidence for affected rows. Complete matching receipts produce `passed`; a missing, stale or failing result produces `blocked`.

The CLI validates supplied receipt fields. Your target runner owns screenshots, accessibility-tree or interaction evidence, package identity and test environment. A passing matrix does not sign off a release or independently authenticate reported observations.
