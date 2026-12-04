# <Change title> — Design

<!-- TEMPLATE: Copy to docs/specs/changes/YYYY-MM-DD-<change>/design.md. Keep the section order; delete
sections that don't apply (the six marked "required" must stay). Target ≤ 250 lines. Behaviour lives ONLY in
the delta specs (specs/<capability>/spec.md) and contract shapes ONLY in docs/contracts/ — link, never repeat. -->

- **Status:** Draft <!-- Draft → Approved YYYY-MM-DD → Implemented → Archived -->
- **Version:** 0.1 <!-- 1.0 on approval; each amendment bumps it -->
- **Date:** YYYY-MM-DD
- **Branch:** `feature/<change>`
- **Roadmap feature:** <feature> (docs/specs/roadmap.md)
- **Builds on:** <earlier changes / capabilities>
- **Capabilities:** new `<capability>` · modified `<capability>` · removed —
- **Contracts:** `docs/contracts/<file>.md` (new | updated, compatible? yes/no)

## Why
<!-- required · ≤ 5 lines: the problem, and why now. -->

## What changes
<!-- required · ≤ 10 bullets; link each capability delta. -->
- <Change> — see [`specs/<capability>/spec.md`](specs/<capability>/spec.md)

## Goals / Non-goals / Anti-goals
<!-- required · anti-goals = what would make this a failure even if it technically works. -->
- **Goals:**
- **Non-goals:**
- **Anti-goals:**

## Locked decisions
<!-- required · one row per decision. -->

| Decision | Choice | Alternatives considered | Why |
|----------|--------|-------------------------|-----|
| | | | |

## Component map
<!-- ≤ 3 lines per touched component; delete untouched ones. -->
- **server** —
- **db** —
- **app** —
- **iam** —
- **queue** —

## End-to-end flow
<!-- Numbered steps across components. Optional Mermaid sequence diagram. -->
1.

## Contracts
<!-- One line per contract; shapes live in docs/contracts/ and are approved with this design. -->
- `docs/contracts/<file>.md` — new | updated (v<x.y>), compatible: yes | no

## Component detail
<!-- The "how" that was decided, per touched component: ports/adapters, migrations, screens, config. -->

## Error handling & resilience
<!-- Failure mode → behaviour. Should mirror the failure scenarios in the deltas. -->

| Failure | Behaviour |
|---------|-----------|
| | |

## Privacy & security gate
<!-- Each new data item / cleartext field and why it's needed. -->

| Data | Where | Justification |
|------|-------|---------------|
| | | |

## Testing
<!-- required · tiers and harness changes. Acceptance = every delta scenario (tagged
spec:<capability>/<scenario-slug>) + the manual acceptance steps below. -->
- **Automated:**
- **Manual acceptance:**

## Open risks & deferred
<!-- Each with the feature that owns it. -->

| Item | Owner feature |
|------|-------------|
| | |

## Builder's discretion
<!-- required · what is deliberately left to the implementer. -->

## Amendments
<!-- Dated log of post-approval changes; each bumps Version. -->

| Date | Version | Change |
|------|---------|--------|
