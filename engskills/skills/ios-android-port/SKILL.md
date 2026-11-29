---
name: ios-android-port
description: Plan an iOS-to-Android port from source behaviors, record platform differences, and check evidence for a bounded parity claim.
---

# iOS to Android parity

Start at the source app’s real entry points, then follow navigation, state transitions, service calls and referenced assets. Make one item per independently observable behavior. Cancellation, a late response and a successful save may need separate items even on the same screen. Retain the existing Android implementation where practical. To compare approaches, exercise one vertical slice containing the riskiest platform interaction and its actual consumer.

Supply a JSON object with `port_contract`. Name the scope, `ios_build`, `android_build` and `items`. Each item supplies a distinct `id`, `source` locator, `kind`, `behavior`, `fixture`, common `expected` user outcome and `strategy`. Use `reuse`, `reimplement`, `substitute` or `unresolved`. For a substitute, record the visible `difference` and an accepted `decision_ref`. An outstanding decision remains visible in the plan and prevents acceptance.

| Kind | Required artifact kind | Compare |
| --- | --- | --- |
| ui | screenshot | Identical fixture, language, theme and comparable width. Check loading, focus, empty and failure states where applicable. |
| navigation | interaction_trace | Entry, payload, stack, dismissal, cancellation and preserved state. |
| motion | recording | Start, interruption, settling and final state. Capture reduced-motion variants when in scope. |
| api | protocol_trace | Field semantics, errors, cancellation, retries, streaming and the consuming UI. |
| platform | device_trace | Platform behavior, permission state, denial, lifecycle and hardware on the declared device. |
| asset | render_capture | Render the resource at its actual consumer with matching variants. Verify permission to redistribute before copying it. |

Run `js-cli "iOS to Android port" -i examples/port.json` to get a plan. In the actual project, map builds to immutable versions and give each fixture a stable definition. Use separate fixtures for different screen sizes, platform permissions and failure branches.

## Submit measured comparisons

Run the project’s own adapters on both platforms. From the project working directory, pass the original contract plus a `port_receipt` with `plan_id`, a paired `run_id` and `comparisons` keyed by item ID. Each item maps `ios` and `android` to separate normalized observation JSON files. Every file reference has `path` relative to the current working directory and its lowercase `sha256`. Compute hashes from the files produced by that run.

For example, the receipt links both reports from the same comparison run. Replace each placeholder with the value from your run and cover every item in the contract.

```json
{"port_receipt":{"plan_id":"<plan digest>","run_id":"pair-17","comparisons":{
  "dismiss-search":{"ios":{"path":"results/ios-close.json","sha256":"<file digest>"},
                    "android":{"path":"results/android-back.json","sha256":"<file digest>"}}
}}}
```

Each observation contains `run_id`, `item_id`, `platform` (`ios` or `android`), `build`, `fixture`, `observed`, `evidence_kind` from the table and an `artifact` file reference pointing to the actual capture. Adapt observations from assertions or a recorded human comparison. Retain original captures and stable references to the decision. A hash proves byte identity. The project adapter or human reviewer owns the interpretation of pixels and behavior.

A contract alone returns `planned`. A receipt returns `passed` only for the declared items with matching observations and readable, hash-matched artifacts on each platform. Outdated builds, missing files, wrong evidence kinds and open substitutions return `blocked`. The public sample is synthetic and describes a plan.
