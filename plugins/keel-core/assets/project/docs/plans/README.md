# Plans

One plan per change: `docs/plans/YYYY-MM-DD-<change>.md`, written by `superpowers:writing-plans` from the
approved change spec, starting from keel-core's plan header template (used by `/keel-core:plan-inputs`).

## What a plan must contain

- **Full Superpowers detail** — file map, exact names and signatures, test names with their assertions, commands
  with expected output, commit points. Intent must be visible to the implementer and to automated review.
- **`**Change:**`** — the change folder it implements.
- **Pinned inputs** — path · Version · commit SHA for the design, every delta, every touched capability spec, and
  every contract. Fill after the spec is approved and committed (`git rev-parse HEAD`). A capability this change
  creates is pinned as `new`: `pins` then checks it does not exist yet.
- **Scenario coverage** — every ADDED/MODIFIED scenario mapped to a task, a test, and its
  `spec:<capability>/<scenario-slug>` tag.
- **Living-plan log** — deviations, verified API facts, and deferred findings, appended as you execute.

## While executing

- Start each task with `keel-specs pins docs/plans/<plan>.md`. A failing pin means an input changed
  under you (often another change merged first): amend the spec and refresh the pins before continuing.
- Finish with `keel-specs coverage <change>` and `keel-specs archive <change>` in the same PR. After archiving, `pins`
  reports the plan as historical and stops checking it.

## Index

<!-- TEMPLATE: keep current. -->

| Plan | Change | Status |
|------|--------|--------|
| | | |

Status: ⬜ not started · 🟨 in progress · ✅ done (definition of done passed)
