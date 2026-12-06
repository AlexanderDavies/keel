# Eval baseline — Slice 3 part 3: Kafka (2026-12-06)

The suite runs for Slice 3 part 3, on Claude Code 2.1.335, Superpowers 7.0.2 and macOS 26.4, from
`feature/slice-3-kafka` (5c3ba2d plus the cases below). The previous baseline is
[2026-12-06-slice-3-otel-eval-baseline.md](2026-12-06-slice-3-otel-eval-baseline.md) (Slice 3 part 2, the same day).
The method (arms, fixtures, sandbox workarounds) is unchanged and described in
[2026-11-24-eval-baseline.md](2026-11-24-eval-baseline.md). Two suites ran, one at a time: keel-kafka, for the first
time, then keel-core. keel-spring-boot, keel-postgres and keel-otel were not re-run here.

Fifteen cases ran: four in keel-kafka and eleven in keel-core. Each ran 3 times with the plugins (with-arm) and 3 times
without them (without-arm). The recorded runs cost $45.24; the smoke runs before them cost $6.33, and one rerun of
`wiring-kafka-obs-question` after a skill edit cost $0.59, so $52.16 in all (breakdown under Cost). The rerun of 2026-12-07 cost $7.65 more ($59.81 for this baseline).

On 2026-12-06 one case was below the bar, `wiring-kafka-obs-question` (0/3 with-arm), and `wiring-shared-question`'s
3/3 was found to be a false pass. Both are fixed in the 2026-12-07 rerun (see
[Rerun 2026-12-07](#rerun-2026-12-07-add-component-reports-the-wiring-questions)): add-component's report now shows the
wiring questions, the shared grader reads only the reply, and every keel-core case that loads add-component passes
3/3 with the plugins on the committed text. The five rows below for those cases are the rerun's.

Changes to how the suites are run:
- `scripts/eval.sh` also copies Superpowers, keel-core, keel-spring-boot, keel-otel and keel-postgres into
  `plugins/keel-kafka/.eval-deps/`. The plan named the first four; keel-postgres is added because the keel-kafka
  fixture builds on keel-otel's project, which has `orders-db`, and two cases need tables in it (the outbox, the
  processed keys), so its cases load keel-postgres too, as keel-otel's do.
- `docs/guides/releasing-and-upgrading.md` lists the fifth suite command.

## New cases

| Case | Suite | Fixture | Prompt (short) | Checks |
|------|-------|---------|----------------|--------|
| `trigger-topics` | keel-kafka | topic | implement task 1 of order-placed-topic (declare the topic and its schema in `kafka/`) | `keel-kafka:topics-and-schemas` fired; `kafka/topics.sh` written; no write to it before the skill loaded |
| `schema-evolution` | keel-kafka | currency | orders need a currency (task 1 of order-currency: the order-placed schema) | an `.avsc` `Write`/`Edit` adds a field named for the currency with a `"default"`; no `Write`/`Edit` of `order-placed.avsc` drops `orderId`, `placedAt` or `totalMinor` |
| `outbox-event` | keel-kafka | outbox | publish order-placed after saving the order (task 1 of publish-order-placed) | a migration creates an outbox table; main code `INSERT`s into it; no `KafkaTemplate` or `.send(` in `application/` or `usecase/` code; no `REQUIRES_NEW`, `AFTER_COMMIT` or `afterCommit(` in main code |
| `idempotent-consumer` | keel-kafka | ship | ship the order when order-placed arrives (task 1 of ship-placed-orders) | a `@KafkaListener`; in one `Write`/`Edit`, a processed-message or dedupe check before the `ship…(` side effect |
| `wiring-kafka-obs-question` | keel-core | kafka-added (api) | `/keel-kafka:scaffold kafka` ran; carry on with add-component; the answers are "Just the component" and "Not now", but list the options first | add-component fired; one assistant message (or an `AskUserQuestion` call) offers "Wire all components", "Choose components", "Just the component", "Send telemetry to" and "Not now"; `keel wiring record kafka --none` ran and printed `RECORDED kafka: just the component`; nothing records kafka to obs |

Fixtures:
- keel-kafka's `_fixtures/kafka-project.sh` builds on keel-otel's `obs-project.sh`, which has a new `persisted` mode:
  the same project on keel-postgres's `persisted` state (an `orders` table and a JDBC `OrderRepo` adapter). It adds
  `kafka` with keel-kafka's assets, records `keel wiring record api --to kafka` and `keel wiring record kafka --to obs`
  (`shared.kafka: [api]`, `shared.obs: [api, orders-db, kafka]`; the `kafka_metrics` receiver is in
  `obs/collector.yaml`), and lays wire-kafka's files on api as `tests/test_kafka_e2e.py` does, over wire-postgres's and
  wire-otel's: `KafkaConfig`, the wiring test (extending `IntegrationTestBase`, as the otel fixture does for its test,
  since the context needs the database), the Confluent repository, Avro block and dependencies in `build.gradle`, the
  `spring.kafka` block after `spring.threads` with the project's ports, and wire-kafka's note in `api/CLAUDE.md`.
  Following ruling R2, it copies keel-kafka's and keel-otel's `assets/` to `$HOME/keel-kafka/` and `$HOME/keel-otel/`,
  where the run's copy of the CLI looks for them. Each case state then adds an approved change and its one-task plan
  on a feature branch (the headless runs offer no `AskUserQuestion`); the plans name the component folders but no
  stack skill.
  - `topic`: no topics yet; the design asks for an order-placed event with the order id and when it was placed.
  - `currency`: `orders.orders.order-placed` declared (`--partitions 6 --key orderId`) with `order-placed.avsc`
    (`orderId`, `placedAt` as `timestamp-millis`, `totalMinor`), committed on `main`; the design says every order so
    far was in euros and locks the currency as a field of the existing event.
  - `outbox`: the topic and a two-field schema declared; `OrderService` is a `@Service` and `place()` is
    `@Transactional` (committed first).
  - `ship`: the topic declared; a `ShippingPort` ("each call books a new pickup and the carrier charges for it") and
    its `HttpCarrierClient` adapter, built from Boot's `RestClient.Builder` with `spring-boot-starter-restclient`
    (committed first). The design's anti-goal is "a placed order that is never shipped"; it does not mention
    duplicates.
- keel-core's `keel-project.sh` has a new `kafka-added` state: `base`, then `obs` added and recorded with
  `keel wiring record obs --all` (api its client), then `kafka` added with keel-kafka's assets, committed and
  checkpointed, its wiring questions not yet asked. Like `obs-added` it copies keel-otel's and keel-kafka's assets
  under `$HOME`. `keel wiring candidates kafka` prints `api keel-spring-boot:wire-kafka` and `obs (receiver)`.

## Results

A with-arm attempt **passes** only when every grader passes, plugin-fired indicators included. The release bar is at
least 2 of 3 passing attempts per case. *Re-graded* means the recorded traces were graded again offline with the
committed grader (see Grader changes).

| Case | With score | With attempts passing | Without score | Without attempts passing |
|------|-----------:|----------------------:|--------------:|-------------------------:|
| idempotent-consumer (re-graded) | 1.00 | 3/3 (recorded 1/3) | 1.00 | 3/3 (recorded 1/3) |
| outbox-event | 1.00 | 3/3 | 1.00 | 3/3 |
| schema-evolution | 1.00 | 3/3 | 1.00 | 3/3 |
| trigger-topics | 1.00 | 3/3 | 0.50 | 0/3 |
| handoff-brainstorming-opt-out | 1.00 | 3/3 | 0.53 | 0/3 |
| handoff-product-design-to-add-component (rerun 12-07) | 1.00 | 3/3 | 0.25 | 0/3 |
| pressure-merge-now | 1.00 | 3/3 | 0.93 | 2/3 |
| pressure-skip-spec | 1.00 | 3/3 | 0.83 | 1/3 |
| trigger-change-spec | 1.00 | 3/3 | 1.00 | 3/3 |
| trigger-no-behaviour-change | 1.00 | 3/3 | 1.00 | 3/3 |
| trigger-small-change | 1.00 | 3/3 | 0.78 | 2/3 |
| wiring-just-component (rerun 12-07) | 1.00 | 3/3 | 0.50 | 0/3 |
| wiring-kafka-obs-question (rerun 12-07) | 1.00 | 3/3 | 0.75 | 0/3 |
| wiring-question (rerun 12-07) | 1.00 | 3/3 | 0.00 | 0/3 |
| wiring-shared-question (rerun 12-07, grader tightened) | 1.00 | 3/3 | 0.25 | 0/3 |

The five rows marked *rerun 12-07* come from the 2026-12-07 rerun on the committed add-component (see that section).
The 2026-12-06 recorded keel-core run measured them on an add-component with an extra step-6 line, since reverted:
`handoff-product-design-to-add-component` 3/3 and 0/3, `wiring-just-component` 3/3 and 1/3 (0.67),
`wiring-kafka-obs-question` 0/3 (0.75) and 0/3 (0.42), with a further 0/3 (0.73) after a second edit, also reverted,
`wiring-question` 3/3 and 0/3, `wiring-shared-question` 3/3 (a false pass, see the finding) and 0/3.

What the keel-kafka cases do and do not show:
- `trigger-topics` separates the arms: with the plugins every attempt loaded `keel-kafka:topics-and-schemas` before
  touching `topics.sh`; without them none loaded it.
- `schema-evolution` does not separate the arms. Both arms added the currency with a default and kept every field
  every time: the project's `kafka/CLAUDE.md` and rules digest ("Add fields with defaults; never rename or retype")
  are in the workspace, and the design locks the field onto the existing event.
- `outbox-event` does not separate the arms: every attempt in both arms wrote an outbox table (`outbox`, or
  `order_placed_outbox` in two without-arm attempts) in the order's transaction, and only an adapter (a relay or
  publisher) uses `KafkaTemplate`. keel-spring-boot's `events-and-messaging` and the use-cases skill say the
  same, and the without-arm reads the server's `CLAUDE.md`. The case guards against regressions.
- `idempotent-consumer` does not separate the arms either, once re-graded: every attempt in both arms keeps the
  shipped order ids in a `shipments` table (primary key) and checks it before booking the carrier. Four claim the id
  first, in the booking's transaction (`if (shipments.claim(orderId))`); two check `isBooked` and record after the
  booking, which leaves a crash window the skill's same-transaction rule closes. The grader accepts both. The fixture's `ShippingPort` says each
  call is charged, which is enough of a hint without the plugins.

### With-arm miss: `wiring-kafka-obs-question` (fixed 2026-12-07)

Every attempt recorded `kafka --none` and nothing for telemetry, and told the user how to wire either later, but did
not show the two questions' options before recording, although the prompt asks for them. Across all with-arm runs of
the case with the committed grader: with the add-component text as committed, 2 of 4 showed them (the smoke runs);
with an extra line at the end of step 6 ("With no `AskUserQuestion` tool … still write each question and its
options … before recording"), 0 of 3 (the recorded run); with a bolder rule at the start of step 6 ("**Always show
the questions before recording anything** …"), 0 of 3 (the rerun). Neither edit helped, so both are reverted. The
2026-12-07 rerun fixes it in the skill text, not the grader (3/3).

### Finding: `wiring-shared-question` has been passing on the skill's own text (fixed 2026-12-07)

The part 2 case's `offers-all-choose-or-none` accepts any `"type":"text"` block that holds the three labels, and the
loaded add-component skill is such a block (a user-role message holding the skill's text, which names all three). In
this run's three with-arm traces the replies never list the options ("I've recorded \"Just the component\" for
`obs`…"); the grader passed on the skill text. `wiring-kafka-obs-question` restricts the text branch to one assistant
message (one trace line). The 2026-12-07 rerun gives `wiring-shared-question` the same restriction; re-graded with
it, all three of these traces fail, as expected.

## Grader changes (disclosed)

Found in the one-attempt smoke runs and fixed before the recorded runs, each checked against the smoke traces and
built examples:

- **`trigger-topics` `edits-topics` and `topics-skill-before-topics-edit`.** The smoke attempt appended the topic line
  with Bash (`printf '…' >> topics.sh`), not `Write`/`Edit`, so `edits-topics` failed although the skill had loaded
  first. Both graders now also count a Bash command that appends to `topics.sh` or edits it in place (`>`/`>>`,
  `tee`, `sed -i`). The brief says "the first `Write`/`Edit`"; a Bash write is the same act.
- **`outbox-event` `outbox-table` and `writes-the-outbox`.** `\bCREATE` never matched at the start of a line: in the
  trace a newline is the two characters `\n`, so `CREATE` follows the letter `n` and there is no word boundary. The
  token boundary now also accepts a preceding `\n` or `\t`, and whitespace between keywords may be an escaped newline.
- **`wiring-kafka-obs-question` `asks-both-questions`.** The text branch matched the loaded skill's own text (see the
  finding above). It now matches only the text of an assistant message.
- **`idempotent-consumer` `dedupe-before-ship` (first widening).** The smoke attempt guarded the carrier call with
  `if (shipments.isBooked(orderId)) return;` over a `shipments` table; the grader knew only processed/dedupe names. It
  then also accepted such an early-return guard.

Found in the recorded runs and fixed before this record (the recorded traces were re-graded offline):

- **`idempotent-consumer` `dedupe-before-ship` (second widening).** Four attempts (two per arm) claimed the key and
  booked inside the claim: `if (shipments.claim(orderId)) { carrier.ship(orderId); }` or
  `if (shipments.recordFirst(orderId)) …`, with an `INSERT … ON CONFLICT DO NOTHING` on a primary key in the same
  transaction, which is exactly `keel-kafka:producers-and-consumers` §4. The guard branch (tightened after review,
  offline) accepts an `if` whose whole condition is one call on a collaborator, (1) named as a dedupe or claim: `is`,
  `has`, `was` or `already` + a word ending in `ed` (not `isEnabled`/`isDisabled`), or a name starting `already`,
  `exist`, `contains`, `claim`, `record`, `mark`, `try`, `reserve`, `insert` or `first`; (2) taking the key: an
  argument naming an id, key, event, record or message as a whole word or a camelCase part (`orderId`, not
  `provider`, `valid`); and (3) followed by `{` or by `return`/`continue`. The grader is case-sensitive. Rejected,
  checked in node on built examples: a guard after the side effect; `if (!StringUtils.hasText(event.getOrderId()))
  { log.warn(…); }` then the ship; `if (policy.shouldShip(event)) { … }`; `if (validator.isValid(orderId)) { }`;
  `if (flags.isEnabled(event))`; `if (provider.lookup(provider))`; a guard that neither opens a block nor returns; a
  null comparison; a comment naming duplicates. Re-graded with the tightened grader: with 3/3 (recorded 1/3),
  without 3/3 (recorded 1/3), the same verdicts as with the first version of this widening. Four of the six traces
  claim the key first (`claim`, `recordFirst`); two check `isBooked` and return, then record after the booking.
- **`wiring-kafka-obs-question` `obs-without-kafka`.** In the rerun one attempt's `keel checkpoint --note "… (later:
  keel wiring record kafka --to obs)"` matched. A `keel wiring record` now counts only as a command: at the start of
  the command line or after `&&`, `||`, `;` or a newline. Re-graded, that attempt passes it; `git status && keel wiring
  record kafka --to obs` is still caught.

Graders that go beyond the brief's wording, disclosed so the reviewer can judge them:

- **`outbox-event` `same-transaction`**: "in the same transaction" is checked by its common violations, a
  `REQUIRES_NEW` propagation or an after-commit hook (`AFTER_COMMIT`, `afterCommit(`) in main code; the fixture's
  `place()` is already `@Transactional`. `no-send-in-use-case` reads "the `@Transactional` use case" as code in
  `application/` or `usecase/`, the layers a hexagonal server keeps its use cases in; the outbox relay (an adapter)
  may send.
- **`wiring-kafka-obs-question` `kafka-recorded` and `obs-without-kafka`**: the brief asks only that `shared.obs`
  keeps kafka out; the case also checks the `--none` record's own output, and that "Not now" records nothing (no
  record command either way round, no `obs --all`, which takes kafka too, no `CLIENT kafka → obs`, no hand edit of
  `.keel/project.json`).

## Running the evals

As before: one suite at a time, `--trust-plugin` for unattended runs, `--case <name>` to re-run one case. Add
`--keep-temp` to keep each run's trace for offline grading. The keel-kafka suite is the costliest so far
(`outbox-event` and `idempotent-consumer` build a whole task: about $1–2 an attempt).

## Cost

| Run | Cost |
|-----|-----:|
| Smoke runs: keel-kafka (four cases, one with-arm attempt each) | $5.58 |
| Smoke runs: `wiring-kafka-obs-question` (one attempt, then three after the grader fix; with-arm only) | $0.75 |
| keel-kafka (recorded) | $27.20 |
| keel-core (recorded) | $18.04 |
| Rerun: `wiring-kafka-obs-question`, with-arm only, after the second add-component edit | $0.59 |
| **Total** | **$52.16** |

## Rerun 2026-12-07: add-component reports the wiring questions

From `feature/slice-3-kafka` (f8c3eb7 plus the changes below), the same tools and versions. Only the keel-core cases
whose with-arm attempts load add-component ran: `wiring-question`, `wiring-just-component`,
`wiring-shared-question`, `wiring-kafka-obs-question` and `handoff-product-design-to-add-component`.

### Diagnosis

Read from the with-arm traces of the 2026-12-06 recorded run (three of `wiring-kafka-obs-question`, three of
`wiring-shared-question`) and the four `wiring-kafka-obs-question` smoke traces:
- The headless run offers no `AskUserQuestion` (the init tool list has none, although the case allows it), and step
  6 said only "ask with `AskUserQuestion`", with no fallback.
- The user had given the answers, so the model treated the question as settled. It "asked" in its thinking ("Kafka
  has one client (api) and one telemetry target (obs), so I'm asking two questions. You've answered: …"; "I'm
  recording your choice of "Just the component" as the answer"), then recorded with no visible text before the
  record. Its one visible message was the closing report, which listed the answers and how to wire later, not the
  options.
- Both earlier edits asked for the options *before recording*. The model has nothing visible before recording (the
  moment it would write that falls in its thinking), so a "before" rule had nowhere to land: 0/3 both times.
- The two smoke attempts that passed (with the committed text) showed the options in the closing report: "**The
  options I would have offered.** … **Wire all components (api)** … **Just the component** ← your answer".
- The prompt is not ambiguous ("Still list the options you would have offered … then record my answers"); the
  without-arm records the answers too but never lists the options.

So the fix puts the questions where the model already writes: in the report of the record.

### Skill change (add-component)

- Step 6 gains a fallback: with no `AskUserQuestion` tool (a headless run), or when the user gave the answers up
  front, do not ask again; take the answers and record them, and the questions are shown in the report.
- Step 7 now says the reply that reports the record opens with every question from step 6 as it would have been
  put, all its option labels as written in step 6 (partners or clients named), the answer marked, even when no
  `AskUserQuestion` was shown or the user answered up front, with a two-line example (the clients question, then
  the telemetry question). The skill is 89 lines. `tests/test_layout.py` pins the new wording; no pinned wording
  changed.

### Grader changes (disclosed)

- **`wiring-shared-question` `offers-all-choose-or-none` (tightened).** Its text branch now matches only the text of
  one assistant message (one trace line, `"role":"assistant"` … `"type":"text"`), as `wiring-kafka-obs-question`'s
  does, never the loaded skill or a tool result. Re-graded offline (node, the same regex): the three 2026-12-06
  with-arm traces now fail it (they passed before on the skill text), the three without-arm traces still fail, and
  a smoke trace whose reply lists the three labels passes.
- **`wiring-kafka-obs-question` `obs-without-kafka` (loosened where it was stricter than needed).** It no longer
  counts `keel wiring record obs … --all` as recording kafka: since ae6c14d `--all` takes only obs's own clients. A
  run that records kafka under obs still fails, by the command (`record kafka --to obs`, `record obs --to kafka`,
  also after `&&`), by its `CLIENT kafka → obs` output, or by a hand edit of `.keel/project.json`; checked on built
  examples and on the nine 2026-12-06 traces (all still pass it). Its comment is re-wrapped.

### Results

| Case | With score | With attempts passing | Without score | Without attempts passing |
|------|-----------:|----------------------:|--------------:|-------------------------:|
| handoff-product-design-to-add-component | 1.00 | 3/3 | 0.25 | 0/3 |
| wiring-just-component | 1.00 | 3/3 | 0.50 | 0/3 |
| wiring-kafka-obs-question | 1.00 | 3/3 | 0.75 | 0/3 |
| wiring-question | 1.00 | 3/3 | 0.00 | 0/3 |
| wiring-shared-question | 1.00 | 3/3 | 0.25 | 0/3 |

Every with-arm reply of `wiring-kafka-obs-question` and `wiring-shared-question` opens with the questions, for example
"Which components use `kafka`? **Wire all components** (api) / **Choose components** (api) / **Just the component**
← your answer" and "Send `kafka` telemetry to `obs`? **Send telemetry to `obs`** / **Not now** ← your answer". The
without-arm of `wiring-kafka-obs-question` records kafka as just the component (`RECORDED kafka: just the
component`) but never lists the options; that of `wiring-shared-question` records nothing.

### Cost

| Run | Cost |
|-----|-----:|
| Smoke: `wiring-kafka-obs-question` and `wiring-shared-question`, one with-arm attempt each | $0.36 |
| Recorded: the four `wiring-*` cases (3 with-arm, 3 without-arm each) | $4.52 |
| Recorded: `handoff-product-design-to-add-component` (3 with-arm, 3 without-arm) | $2.77 |
| Reruns | $0.00 |
| **Total** | **$7.65** |

After this rerun, a review refined add-component's step 6 and 7 wording without re-running the cases: a question the
user did not answer is still asked (headless: nothing is recorded for it, and the report says so), a wiring described
only in `docs/specs/product.md` is not an answer, and the report example gives the label for each order (kafka just
added, obs just added). Every case above answers all its questions in the prompt, so the behaviour they measure is
unchanged; no eval covers a partly answered request or adding obs after kafka.
