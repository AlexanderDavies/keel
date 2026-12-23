# Reference app adoption — Cloak moves to Keel (2026-12-15)

Cloak is the first real project on Keel. It is an end-to-end encrypted messenger built on Superpowers alone through
five slices (walking skeleton, observability, Slices 1–3), with six components: `server` (Spring Boot),
`db` (Postgres), `queue` (Kafka), `iam` (Keycloak), `obs` (otel-lgtm) and `app` (iOS). Its adoption was the
acceptance run for `keel adopt`, `add-component --adopt` and `/keel-core:adopt`
([design](../design/2026-12-15-adopt-design.md), [plan](../plans/2026-12-15-adopt.md)). It ran in overwrite mode,
on Cloak's branch `feature/2026-12-15-adopt-keel`.

## Result

- `keel adopt --overwrite` replaced the root `CLAUDE.md`, `README.md`, `dev.sh` and `docs/contracts/README.md`,
  merged `.claude/settings.json` and `.gitignore`, and wrote the rest. Cloak's text was carried back into the
  project-owned parts.
- All six folders were adopted as components, with their stack facts corrected to what they really run (Postgres 16
  with one role, otel-lgtm with no Collector, Kafka 3.8 with the Schema Registry on 8085, Keycloak 26.0). Their
  wiring was recorded as it is.
- The two architecture guides (about 2,600 lines) gave way to the keel-spring-boot and keel-ios skills. Cloak's own
  rules (privacy guardrails, the encryption, transport and on-device AI boundaries) moved to each component's
  `CLAUDE.md` Project notes, and five ADRs record the decisions that span slices.
- Five pre-Keel slices became archived changes, with 96 scenarios across 7 capabilities. Each scenario is tagged on
  the existing test that proves it. `keel-specs coverage` is OK for every change; the server's full check (150
  tests) and the iOS gate (156 tests, 98.1 % coverage) pass.
- The adoption audit found 4 fix-now items (realm hardening, Flyway `lock_timeout`, the iOS privacy manifest, a server
  `Dockerfile`) and 5 roadmap restructures (SwiftPM package split, Postgres role split, Keel Collector and alerts,
  topics and schemas as code, IAM runbooks).

## Issues found in Keel

| # | Issue | Outcome |
|---|-------|---------|
| 1 | Keel had no way to bring an existing repository under it. | Fixed: `keel adopt`, `add-component --adopt`, `suggest-component --adopt` and `/keel-core:adopt`. |
| 2 | `keel preference get isolation` fails before `.keel/project.json` exists, so the adopt skill could not record the user's choice up front. | Fixed: the skill asks first and saves the preference right after `keel adopt`. |
| 3 | `--overwrite` replaced Cloak's `.gitignore`, so Pods and build output were no longer ignored. | Fixed: `.gitignore` is merged as a union of lines in both modes (test added). |
| 4 | An adopted component's stack record claimed Keel's defaults (`postgres:18.7`, three roles) instead of what the folder runs. | Fixed: `add-component --adopt` prints a `FACTS` line to check and correct (test added), and the skill makes that a step. |
| 5 | Adopting the iOS app wrote a `/v1/ping` contract and fixture for an endpoint Cloak does not have. | Fixed: in adopt mode a stack's project files are reported `ABSENT` and not written (test added). |
| 6 | Keel's `dev.sh` replaced one that also created the Kafka topics after `up`. | Fixed: the skill carries every project step a replaced script had back in, outside Keel's blocks, and runs it. |
| 7 | `keel wiring record` prints `missing file` for block files an adopted folder lacks (`topics-lib.sh`, `export-realm.sh`, `collector.yaml`, `infra.yaml`). | Known limit: the warning is accurate; the files arrive with the matching roadmap restructure. |
| 8 | Each generated CI job assumes Keel's skeleton (initdb, a Collector, topics-lib, realm-check, XcodeGen without CocoaPods). | Known limit: the skill has the user rewrite each job inside the `components` block, which `keel upgrade` never refreshes. |
| 9 | The Keel-owned text of an adopted component's `CLAUDE.md` describes Keel's skeleton (Postgres 18, `initdb/`), not the folder. | Known limit: each component's Project notes say what is really there and point to the audit. |
| 10 | keel-ios taught a `// spec:` comment above `@Test`, which `keel-specs coverage` skips by design (a commented-out test must never count), so an iOS project following it had no covered scenarios. | Fixed: keel-ios teaches the display name for one scenario and a `.spec(…)` trait for several; a test checks every documented example is found. |
| 11 | The gate checks coverage of every change archived on the branch against today's tests, so converted history cannot describe behaviour a later slice replaced (Phase 0's UUID `deviceId` envelope). | Known limit, by design: the skill now says to write each delta from the scenarios that still hold, from the tests that prove them, and keep the old design verbatim beside it as `pre-keel-design.md`. |

| 12 | `keel adopt` recorded the current branch as `default_branch`, and the skill has switched to the adoption branch by then (found by the iOS reviewer). | Fixed: `origin/HEAD`, else a local `main` or `master`, else the current branch; `--default-branch` overrides (tests added). |
| 13 | Adding the queue and iam brought back the obs Collector image the FACTS step had removed: every `add-component` backfilled each recorded component from `stack.json`. | Fixed: an adopted record is not backfilled (test added). |
| 14 | The compose healthcheck `pg_isready` over the Unix socket also answers initdb's temporary server, so Flyway could connect before Postgres listened on TCP (found by the spring-boot reviewer). | Fixed: `pg_isready -h 127.0.0.1` in compose and CI (test added). |
| 15 | The inline whole-folder audit missed most of what the stack reviewers then found: Keycloak's admin console and obs' Grafana Admin open to the LAN, an unawaited Kafka send with no outbox, schema `CHECK`s, telemetry naming. Issue 9's Project notes also did not say which commands in Keel's block fail. | Fixed in the skill: a red flag against auditing inline, and a step that lists in Project notes every file, command and guarantee of Keel's block the folder lacks. |
| 16 | `keel-specs pins` treated a plan as archived only when its **Change:** path was missing, so a converted plan that names `changes/archive/<change>/` had its historical pins checked against today (found by the spec reviewer). | Fixed: a **Change:** path inside the archive is historical too (test added). |
| 17 | keel-postgres's templates: Flyway 13 warns that `initSql` is deprecated (use an `afterConnect` callback); `pg_stat_statements` is preloaded only in the compose template, not the CI service or the Spring Testcontainers wiring; the `migrated` sidecar runs the full Postgres image to sleep. | Open: a keel-postgres follow-up (reviewers of the reference app's R2 PR). |
| 18 | Cloak's first fix-now PR committed `scripts/__pycache__/*.pyc`: neither Cloak's `.gitignore` nor Keel's project template ignored Python bytecode, and Keel ships Python (`iam/lib/realm-check.py`) into projects (found by both reviewers). | Fixed: the project `.gitignore` ignores `__pycache__/` and `*.pyc`; adoption merges them in. |
| 19 | Starting Cloak's fix now 1, `keel lane set` ran before the branch existed and wrote `.keel/evidence/main.json` for the default branch; nothing refused it. | Fixed: `keel lane set` refuses the default branch and says to create the change's branch first. |
| 20 | Cloak's fix now 3 found `realm-check.py` silent on keel-keycloak:realm §9: a realm with login and admin events off passed, so the adoption audit could only find the gap by reading the file. | Fixed: `realm-check.py` fails events or admin events off, an expiry unset or above 7 days (604800 s), and admin event details on. |
| 21 | Cloak's fix now 6 found a failed Kafka send logged its key (the recipient `sub`) and value: Spring's default `LoggingProducerListener` (Boot's template, Keel's dead-letter templates, any hand-built typed template) and `KafkaTemplate`'s DEBUG lines print whole records. Its reviewers also found `send()` could block 60 s for metadata before the delivery timeout began. | Fixed: wire-kafka declares a `kafkaProducerListener` without contents and gives it to every template, sets a topic-only record formatter, and sets `max.block.ms=10000`; the rule is in producers-and-consumers §1, and the wiring test checks a failed send at DEBUG. The producer factory's TRACE lines still print records, so the skills say never to TRACE that package. |
| 22 | Cloak's fix now 7 found Boot 4's OTLP defaults looser than keel-otel:telemetry §8: span and log exporters connect for 10 s and the span processor waits 30 s per export, while §8 named only `...tracing.export.otlp.timeout`. The skeleton stated no bounds. `management.otlp.metrics.export.connect-timeout`/`read-timeout` never reach Micrometer's OTLP sender (fixed at 1 s / 10 s), and OTLP exporters never block the caller, so a fail-open test is a guard, not a probe of the timeouts. | Fixed: §8 names every bound and says the metrics sender is fixed; the skeleton and the wired fixtures set 10 s per export, 2 s to connect and a 10 s span-processor wait; wire-otel's older-server list adds them. |
| 23 | Cloak's fix now 8 found refused tokens (wrong issuer, altered signature, `alg: none`, expired) answered by Spring's own `BearerTokenAuthenticationEntryPoint`: an empty body and a `WWW-Authenticate` naming the failed check. Cloak had set its envelope entry point only on `exceptionHandling`, as api-and-errors §14.3 described; wire-keycloak's fixture sets it on both, but no rule said so. | Fixed: §14.3 says to give the entry point and access-denied handler to `oauth2ResourceServer` as well; the Keycloak reviewer's row 17 asks for the envelope on every refused token, never naming the check. |
| 24 | Cloak's fix now 9 (adding the image) found the server skeleton's `Dockerfile` short of tooling-and-release §20.1: one stage, the fat jar in one layer, and the floating `eclipse-temurin:25-jre` tag. §20.1 said "build with Gradle" in the image while the skeleton copies a jar built outside it, and the CI job built no image, though the architecture checklist asks for one. | Fixed: the skeleton's two-stage `Dockerfile` extracts Boot's layers (`-Djarmode=tools … extract --layers`) and runs them on a JRE pinned by version and digest as uid 1001, with a `.dockerignore` admitting only the boot jar. §20.1 describes it. The CI job builds the image and checks its user after `check`. `keel upgrade` does not touch an existing project's CI job, `Dockerfile` or `.dockerignore`, so existing projects copy them by hand. |
| 25 | Cloak's fix now 10 changed an envelope contract and found none of Cloak's six contracts carried a `**Version:**` line, though the contracts README says to bump `Version` on every change. `keel-specs pins` checks a pinned Version only when the file has that line, so an unversioned contract escaped the pin check and nothing said so; the adoption audit did not list it. | Fixed: `keel-specs check` warns on each `docs/contracts/*.md` (not `README.md`) without a `**Version:**` line. A warning, not an error, so existing projects keep passing. |
| 26 | Cloak's fix now 12 moved the app's URLs into `.xcconfig` files, copying the keel-ios skeleton, whose `Staging` and `Release` xcconfigs ship `https://api.staging.example.com` and `https://api.example.com`. A Staging or Release build nobody configured would start normally and send signed-in requests, bearer token included, to a host the project does not own; the startup-error screen that exists for exactly this never fires. | Fixed: both ship an empty `API_BASE_URL`, so such a build stops at the startup-error screen; `test_xcconfig_urls` checks it; the skeleton README and tooling-and-release §17 say so. |
| 27 | Cloak's launch-error-screen review (small-change) ended each report with **Ready to merge?** Yes, No or With fixes, as the spec and stack reviewer agents say, while `keel review record --verdict` takes only `approve` or `changes`; neither definition-of-done nor no-behaviour-change said how one maps to the other, and "the first non-approve verdict" for the combined stack verdict assumed the reviewers already spoke `approve`/`changes`. | Fixed: both skills define `<verdict>` (`approve` for Yes, `changes` for No or With fixes) and the combined stack verdict is `changes` otherwise; `keel review record --help` says the same (test added). |
| 28 | The same change added a requirement to a capability spec in the small-change lane, which edits the spec directly; the spec's `**Last changed by:**` header kept naming the archive of the change that last touched it, because the lane has no change folder and said nothing about the header (found by the code reviewer). | Fixed: the small-change `spec` step sets the header to the change's branch, which names the PR (test added). |
| 29 | Cloak's first feature after adoption (sign-in failure text) dispatched the keel-ios implementer, which still told it to tag tests with a `// spec:` comment above `@Test`; the reviewer checked for the same. Issue 10 fixed the testing skill and the app `CLAUDE.md` but not the two agents, and a guide test asserted the comment form. A test written that way would not count in `keel-specs coverage`; the run used Cloak's display-name tags instead. | Fixed: both agents teach the display name or a `.spec(…)` trait and say a comment does not count; the guide tests require that form, and a docs test fails if any plugin file teaches `// spec:`. |
| 30 | The same session was started in the folder above Cloak, so Cloak's `.claude/settings.json` never enabled the Keel plugins: no `keel-*` skills or agents could be invoked (their files were read directly) and Keel's hooks did not run, so only CI's `keel gate` stood behind the lane steps. | Not a Keel defect, but undocumented: the README now says to start each session in the project folder, and a docs test keeps the sentence. |

## Conflicts between Cloak's old rules and Keel

- Cloak squashed and rebased before opening a PR; Keel says not to squash reviewed commits before the PR (the review
  evidence records the reviewed tree) and to squash-merge instead. Keel's rule applies.
- Cloak's guides numbered their sections (`ARCHITECTURE_GUIDE §7.4`); its code comments cited them. Those comments now
  name the Keel skill that carries the section.

## Departures from the adopt skill in this run

- The whole-folder audit (step 8.2) was first done inline against each stack's skills. When the user started the
  definition-of-done review, the stack reviewers' findings were added to it (issue 15).
- Postgres 18 with three roles (roadmap R2) was built in the adoption PR, on the user's call, against the red flag
  "fixes go in their own lane"; Cloak's ADR 0006 records it.
