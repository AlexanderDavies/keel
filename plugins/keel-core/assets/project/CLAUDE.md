# {{AppName}}

<!-- Project-owned: replace with a 2–3 sentence product summary. Keel never edits outside keel:begin/end blocks. -->

## 1. Product invariants

These sit above every other instruction. When a request would break one, say so before doing anything else.

1. **<Invariant>.** <Rule and why it matters.>

## 2. Project notes

<!-- Project-owned: anything specific to this product (domain terms, constraints, people, environments). -->

<!-- keel:begin workflow -->
## 3. Workflow — Keel on top of Superpowers

Keel's skills and Superpowers' skills split the work as below. If any skill might apply, invoke it before acting.
Specs live in `docs/specs/` (capabilities = current behaviour, changes = proposals), plans in `docs/plans/`,
contracts in `docs/contracts/`. This project overrides Superpowers' default locations: brainstorming write-ups go
through `/keel-core:change-spec`, plans through `/keel-core:plan-inputs`.

This section outranks Superpowers' own instructions:

1. Steps run in lane order by default. Never skip, reorder or shortcut one, including when a Superpowers skill points elsewhere. Leaving the path needs the user to ask, say what instead, and record the override.
2. Superpowers exits and their replacements:
   - brainstorming's "write the design to `docs/superpowers/specs`" and "invoke writing-plans and no other skill" → `/keel-core:change-spec` first, then `superpowers:writing-plans`;
   - subagent-driven-development / executing-plans' final whole-branch review → skipped: `/keel-core:definition-of-done`'s review loop is the whole-branch review (code, spec and stack reviewers);
   - subagent-driven-development / executing-plans' "delete this plan's workspace" → first copy every `Ruling:` and `minor (deferred)` line from its ledger into the plan's living-plan log and commit it;
   - subagent-driven-development / executing-plans "use `superpowers:finishing-a-development-branch`" → `/keel-core:definition-of-done` first;
   - the implementer template's `general-purpose` agent type → the stack implementer named in the task.
3. Propose the lane (`feature`, `small-change` or `no-behaviour-change`) at the start and get it confirmed. Moving up is automatic; moving down is the user's `! keel lane set <lower lane>`, never Claude's.
4. Lanes: `feature` (needs a written design; a new feature, meaning a requirement the capability spec does not have yet, always goes in this lane), `small-change` (small, clear change to an existing requirement with nothing to decide) and `no-behaviour-change` (refactor or fix to the spec as written). `keel gate` checks the steps each lane requires; CI runs it. The local hook is a heuristic backstop: it denies Claude recording overrides, lowering a lane, and gated pushes, merges and PR creation without a passing `keel gate`. Only the user records overrides (`! keel override <step> "<reason>"`) or lowers a lane (`! keel lane set <lower lane>`).
5. Protect the default branch on GitHub and require the `keel` check (a merged PR's push relies on it).

{{routing}}
<!-- keel:end workflow -->

<!-- keel:begin definition-of-done -->
## 4. Definition of Done

- [ ] Behaviour driven by a failing test first; failure paths tested; tests that prove a scenario carry `spec:<capability>/<scenario-slug>`.
- [ ] Full gate green for each touched component (e.g. `./gradlew check`), not just the test you iterated on.
- [ ] Assumptions re-verified against the running system.
- [ ] `keel-specs check` passes; `keel-specs coverage <change>` (feature) or `keel-specs coverage --since <base>` (small change) passes.
- [ ] Features: `keel-specs archive <change>` ran in this PR; plan reflects what was built (living-plan log).
- [ ] Contracts and fixtures updated for any cross-boundary change; READMEs updated.
- [ ] Spec review applied (`keel-core:spec-reviewer`) and code review findings fixed or deferred with a reason; human review approved.
- [ ] No secrets, tokens, PII, or user content in logs, metrics, traces, errors, or memory.
- [ ] Memory checkpointed: the branch's snapshot dropped and the next step handed to the default branch.
<!-- keel:end definition-of-done -->

<!-- keel:begin quality-gates -->
## 5. Quality gates and branch flow

- Work on `feature/<name>`, using a worktree or a plain branch per the project's isolation preference (`keel preference get isolation`). Don't squash or rewrite reviewed commits before the PR: `keel gate` in CI checks the commits the reviewers saw. Squash when merging, with GitHub's squash merge.
- `keel gate` requires the lane's reviewers (code, stack and, outside `no-behaviour-change`, spec) to approve. Also run `/code-review` (and `/security-review` for auth, input, secrets, crypto, sensitive data) and get a human review; those are process, not enforced.
- A component's own build (`./gradlew check`) fails on coverage < 90% on meaningful code, lint (Checkstyle/Spotless), and architecture boundary tests. Keel's CI template runs `keel gate` and the spec gates (`keel-specs check`, `pins`, `coverage`); it does not run dependency or secret checks.
<!-- keel:end quality-gates -->

<!-- keel:begin principles -->
## 6. Principles

**Operating principles — every cycle**
1. **Ask, never assume — while designing.** During design and spec work, an ambiguous requirement, contract or ownership → ask with `AskUserQuestion`, offering the options. While a plan executes, decide instead and record it as a `Ruling:` in the ledger (Superpowers' "rulings, not stalls"); stop only for what that skill says stops you.
2. **Validate every assumption** before writing (read the code, run the query) and after (run the test, hit the endpoint, trigger the failure path). Memory is a starting point, not truth.
3. **Every change updates the README** of each affected component, in the same change.
4. **DRY · KISS · SOLID · YAGNI.** One source of truth; simplest design that works; rule of three before abstracting; constructor injection only; add behaviour by adding types.
5. **Runnable and testable locally** with one documented command, never shared cloud.

**Reliability.** Never silently drop work. Persist, then publish. At-least-once with idempotency keys. Every outbound call has a timeout; remote dependencies get declarative retries (idempotent, transient only, backoff + jitter) and a circuit breaker. Classify failures as transient, permanent, or back-pressure. Isolate blast radius. Survive slow dependencies at startup. Telemetry fails open.

**Observability.** OTLP metrics, traces, and logs; every response carries a `traceId` equal to the OTel trace id; business metrics and latency by outcome; no secrets, PII, or user content in any signal; alerts on user-visible symptoms with runbooks.

**Security & privacy.** Most restrictive default. Identity delegated to the IdP; the stable user key is the token `sub`. Trust the token, not the payload. Audited libraries only. Secrets in a secret manager or the Keychain.

**Code clarity.** Clear names and small functions; comments only for the *why*, invariants, or external contracts. Test names follow `state_action_outcome`.
<!-- keel:end principles -->

<!-- keel:begin contracts -->
## 7. Contracts & API evolution

`docs/contracts/` is the single source of truth for REST shapes, real-time frames, and Kafka records; the server is the authority and app fakes use the same fixtures. Contract files for a feature are drafted with its spec and approved with it; a contract change updates file, fixtures, server, and app in one PR. Within `/v1`, changes are additive only; clients tolerate unknown fields and enum values; the server supports every app version at or above the minimum supported version.
<!-- keel:end contracts -->

<!-- keel:begin memory -->
## 8. Session memory

`.keel/memory/current/<branch-slug>.md` is each branch's snapshot (phase, active change, step, next step, open questions, decisions), and `<default-branch>@<branch-slug>.md` is a finished branch's hand-off to the default branch; `.keel/memory/YYYY-MM-DD.md` is the append-only daily log. Both are committed. Write them only with `keel checkpoint` (Keel skills do this at every step; run `/keel-core:checkpoint` otherwise). Memory holds workflow state and decisions only — never secrets, tokens, PII, or user data.
<!-- keel:end memory -->

<!-- keel:begin failure-modes -->
## 9. Known AI failure modes — check your output

1. Constructing collaborators inline instead of injecting them.
2. Treating resilience and security as afterthoughts.
3. Hand-rolling what the framework does declaratively, instead of proving compatibility with a test.
4. The wrong mechanism (e.g. a `TimeLimiter` for blocking calls; use per-attempt timeouts × attempts).
5. Trusting docs or README examples over the real API — spike it.
6. "It can be inferred, remove it" without checking the reference implementation.
7. Silencing the compiler or linter instead of fixing the design.
8. Over-complexity; claiming done without the full gate.
<!-- keel:end failure-modes -->
