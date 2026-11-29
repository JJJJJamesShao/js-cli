---
name: contract-review
description: Review a proposed module architecture, file ownership, dependency order, and safe parallel development waves.
---

# Module contract review

Use for a plan that assigns source files to modules and defines which modules depend on others. The input JSON contains a nonempty `modules` array. Give each module a distinct `id`, a nonempty `files` array, and a `depends_on` array (empty for a root module). IDs use lowercase ASCII letters, digits, and hyphens, start with a letter, and are at most 40 characters.

Each file needs a single owner and an exact relative path. Paths use forward slashes and are compared case-insensitively with Unicode normalization. A declared file cannot be a parent of another declared file. Modules may optionally declare a nonempty `contract` and a `layer` chosen from `foundation`, `shared`, and `domain`. Where both layers are declared, dependencies may point to the same or a lower layer.

The handler reads the provided plan in memory. It returns `status`, structured `findings` with field locations, and `waves`. On a passing plan, each wave lists modules whose dependencies have finished in earlier waves. A blocked plan produces actionable findings and an empty wave list. Correct the cited fields and review the plan again before scheduling work. This validates the plan, not the repository contents or whether implementations satisfy their contracts.
