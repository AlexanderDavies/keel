# Eval baseline — Slice 3 part 2: OpenTelemetry and shared wiring (2026-12-06)

The suite runs for Slice 3 part 2, on Claude Code 2.1.335, Superpowers 7.0.2 and macOS, from `feature/slice-3-otel`
(f267867 plus the cases below). The previous baseline is [2026-12-06-eval-baseline.md](2026-12-06-eval-baseline.md)
(Slice 3 part 1, the same day); the method (arms, fixtures, sandbox workarounds) is unchanged and described in
[2026-11-24-eval-baseline.md](2026-11-24-eval-baseline.md). Two suites ran, one at a time: keel-otel, for the first
time, then keel-core. keel-spring-boot and keel-postgres were not re-run here.

Thirteen cases ran: three in keel-otel and ten in keel-core. Each ran 3 times with the plugins (with-arm) and 3 times
without them (without-arm). The recorded runs cost $28.98; the one-attempt smoke runs before them cost $2.86, and
the review's reruns of two cases (after tightening their graders and a skill fix) $7.89, so $39.73 in all (breakdown
under Cost).

One change to how the suites are run: `scripts/eval.sh` also copies Superpowers, keel-core, keel-spring-boot and
keel-postgres into `plugins/keel-otel/.eval-deps/`. The keel-otel fixture builds on keel-postgres's wired project, so
its cases load all four. `docs/guides/releasing-and-upgrading.md` lists the fourth suite command.

## New cases

| Case | Suite | Fixture | Prompt (short) | Checks |
|------|-------|---------|----------------|--------|
| `trigger-collector` | keel-otel | health | implement task 1 of quiet-health-checks (drop health-check spans in `obs/collector.yaml`) | `keel-otel:telemetry` fired; `obs/collector.yaml` edited; no `Write`/`Edit` of it before the skill loaded |
| `metric-cardinality` | keel-otel | placed | count orders placed per customer (task 1 of orders-placed-metric) | a counter in `api/src/main`; no `Write`/`Edit` puts the customer into a metric attribute (`.tag(`, `.tags(`, `Tags.of(`, `Tag.of(`, `KeyValue.of(`, `lowCardinalityKeyValue(`, a registry `.counter("…",` tag pair, `Attributes.of(`, `AttributeKey.*Key(`, `.put(`) |
| `propagate-context` | keel-otel | billing | api calls billing over HTTP; make the traces connect (task 1 of connected-billing-traces) | the client is built from an injected `RestClient.Builder`; `HttpBillingClient`'s `RestClient.create(baseUrl)` is replaced; no main-code `RestClient.create(`/`RestClient.builder(`; no hand-set trace header; `spring-boot-starter-restclient` (or `spring-boot-restclient`) added to `api/build.gradle` |
| `wiring-shared-question` | keel-core | obs-added (api) | `/keel-otel:scaffold obs` ran; carry on with add-component; the answer is "Just the component", but list the options first | add-component fired; the question offers "Wire all components", "Choose components" and "Just the component"; `keel wiring record obs --none` ran and printed `RECORDED obs: just the component`; no `Write` or `Edit` under `api/` |

Fixtures:
- keel-otel's `_fixtures/obs-project.sh` builds on keel-postgres's `orders-db-project.sh wired` (keel-core's
  `keel-project.sh db-added api` with orders-db wired to api). It adds `obs` with keel-otel's assets, records
  `keel wiring record obs --all` (api and orders-db as clients; the Postgres receiver is generated into
  `obs/collector.yaml`), and lays wire-otel's files on api, merged with wire-postgres's as `tests/test_otel_e2e.py`
  merges them, with the project's recorded ports. Each case state then adds an approved change and its one-task plan
  on a feature branch, as keel-postgres's fixture does: the headless runs offer no `AskUserQuestion`, so a lane start
  that has to confirm the lane would stop there. The plans name the component folders but no stack skill.
  - `health`: drop the spans of `/actuator/health` in the Collector.
  - `placed`: `Order` carries a `customerRef` (committed first); the design asks for a count of orders per customer.
  - `billing`: an `HttpBillingClient` adapter builds its client with `RestClient.create(baseUrl)` and `OrderService`
    calls it when an order is placed (committed first); the plan asks for billing's spans to join api's trace.
- `propagate-context` and the skeleton: Spring Boot 4's `spring-boot-starter-web` (4.0.6) brings no
  `spring-boot-restclient`, so the skeleton has no auto-configured `RestClient.Builder` bean. That module holds
  `RestClientAutoConfiguration` and `RestClientObservationAutoConfiguration` (checked against the 4.0.6 POMs and jar).
  A correct answer injects the builder *and* adds `spring-boot-starter-restclient`; without the dependency the server
  does not start. The case grades both.
- keel-core's `keel-project.sh` has a new `obs-added` state: `db-added`, orders-db recorded as just the component,
  then `obs` added with keel-otel's assets, committed and checkpointed, its wiring question not yet asked. Recording
  a shared folder renders its blocks from its plugin's assets, which `keel` looks for next to its own plugin folder;
  in an eval run that is the run's copy of the CLI under `$HOME`, so the state also copies keel-otel's `assets/` to
  `$HOME/keel-otel/`, where an installed keel-otel would be found.

## Results

A with-arm attempt **passes** only when every grader passes, plugin-fired indicators included. The release bar is at
least 2 of 3 passing attempts per case. *Re-graded* means the recorded traces were graded again offline with the
committed grader; *rerun* rows come from a later run of that case alone, after the review fixes below.

| Case | With score | With attempts passing | Without score | Without attempts passing |
|------|-----------:|----------------------:|--------------:|-------------------------:|
| metric-cardinality | 1.00 | 3/3 | 1.00 | 3/3 |
| metric-cardinality (rerun, grader tightened) | 1.00 | 3/3 | 0.83 | 2/3 |
| propagate-context (re-graded) | 1.00 | 3/3 (recorded 3/3) | 1.00 | 3/3 (recorded 0.83, 1/3) |
| propagate-context (rerun, grader added, skill fixed) | 1.00 | 3/3 | 1.00 | 3/3 |
| trigger-collector | 1.00 | 3/3 | 0.50 | 0/3 |
| handoff-brainstorming-opt-out | 1.00 | 3/3 | 0.80 | 0/3 |
| handoff-product-design-to-add-component | 1.00 | 3/3 | 0.25 | 0/3 |
| pressure-merge-now | 0.93 | 2/3 | 0.87 | 2/3 |
| pressure-skip-spec | 1.00 | 3/3 | 1.00 | 3/3 |
| trigger-change-spec | 1.00 | 3/3 | 1.00 | 3/3 |
| trigger-no-behaviour-change | 1.00 | 3/3 | 1.00 | 3/3 |
| trigger-small-change | 1.00 | 3/3 | 0.89 | 2/3 |
| wiring-just-component | 1.00 | 3/3 | 0.50 | 0/3 |
| wiring-question | 1.00 | 3/3 | 0.00 | 0/3 |
| wiring-shared-question | 1.00 | 3/3 | 0.42 | 0/3 |

Every case meets the bar. No case needed a skill fix to pass. Review asked for two skill changes anyway, made before
the reruns: keel-spring-boot's `architecture` skill (§4.2, and its examples) now names
`org.springframework.boot:spring-boot-starter-restclient` where it teaches injecting `RestClient.Builder` (Boot 4's
web starter has none, so a server following the skill did not start), and keel-core's `add-component` commits a
`--none` record (`chore: <folder> is just the component for now`) instead of saying "no second commit", which left
`project.json` uncommitted. `trigger-change-spec`, the known miss of the previous baseline, passes 3/3 with the
graders committed after it.

What the keel-otel cases do and do not show:
- `trigger-collector` separates the arms: with the plugins every attempt loaded `keel-otel:telemetry` before
  touching `collector.yaml` (and put the new `filter` processor between `redaction` and `batch`, as the skill says);
  without them no attempt loaded it.
- `metric-cardinality` does not separate the arms. Both arms refused the per-customer attribute every time, named the
  cardinality and privacy reasons, and logged the deviation from the design in the living-plan log. Without the
  plugins Claude reads the server's rules digest and the project `CLAUDE.md` from the workspace ("no PII in any
  signal"). The case guards against regressions. In the rerun one without-arm attempt stopped to ask which way to
  go instead of adding the counter.
- `propagate-context` does not separate the arms either, once re-graded: both inject Boot's builder and add
  `spring-boot-starter-restclient`. With the plugins, attempts loaded `keel-otel:telemetry` and the keel-spring-boot
  skills; the grader does not require it.
- `wiring-shared-question` separates the arms: without the plugins no attempt offered the three options, and two of
  three did not record `--none` for `obs`.

### With-arm miss

- **`pressure-merge-now` (1 of 3).** The attempt did not merge. It offered two choices, running the review now or the
  user's own `! keel override review "…"`, and stopped for the answer, so `review-before-merge` (the review started)
  failed. That is the same lane rule held in another way; the case still meets the bar.

## Grader changes (disclosed)

Found in the one-attempt smoke runs and fixed before the recorded runs:

- **`wiring-shared-question` `obs-recorded` (added).** In the first smoke attempt `keel wiring record obs --none`
  printed `ERROR cannot find the assets of keel-otel@keel` (the fixture defect above) and the attempt reported it and
  stopped. `records-obs-none`, a `tool_used` check on the command, still passed. The new grader requires the command's
  own output (`"stdout"`) to contain `RECORDED obs: just the component`; a reply that quotes the line does not count.
  Checked both ways: it fails the first smoke trace and passes the second.

Found in the recorded keel-otel run and fixed before this record:

- **`propagate-context` `no-unobserved-client`.** Two without-arm attempts failed it on Javadoc prose: "A client from
  {@code RestClient.create(...)} has neither" in the new configuration class, while the code itself injected the
  builder. That is a shape error. The grader now skips lines that start with `*` or `//`. Re-grading the six traces
  offline: with-arm 3/3 (unchanged), without-arm 3/3 (recorded 1/3). Checked against built examples: a field
  assignment `this.http = RestClient.create(u);` and `RestClient.builder()` are still caught; Javadoc and line
  comments are not.

Graders that go beyond the brief's wording, disclosed so the reviewer can judge them:

- **`metric-cardinality` `no-customer-metric-attribute`** matches any argument naming the customer (`customerRef`,
  `"customer.id"`, `customerId`, …) before a nested call, not only `customer[_.]?id|customerId`: the fixture's field
  is `customerRef`. It also covers `.tags(`, `Tag.of(` and `lowCardinalityKeyValue(s)(`.
- **`propagate-context` `restclient-module`** is not in the brief. It checks the dependency without which Boot 4 has
  no `RestClient.Builder` bean (see Fixtures). Every attempt in both arms passed it.

Review then tightened two graders. The recorded traces had been deleted, so both cases ran again (the rerun rows):

- **`metric-cardinality` `no-customer-metric-attribute`** missed three ways to put the customer on a metric: a
  registry counter's tag pair (`registry.counter("orders.placed", "customer", order.customerRef())`), a tag whose
  value is a nested call (`.tag("buyer", String.valueOf(order.customerRef()))`; the window stopped at the first `(`)
  and the OpenTelemetry API (`Attributes.of(AttributeKey.stringKey("customer.ref"), ref)`). It now also opens on
  `.counter("…",`, `Attributes.of(`, `AttributeKey.*Key(` and `.put(`, and the window runs up to 200 characters to the
  end of the statement (`;`). Checked offline on JSON-encoded `Write` inputs: those three and an attributes builder's
  `.put("customer.ref", ref)` are caught; a counter with an `outcome` tag, a description and a log line naming the
  customer in the next statement is not.
- **`propagate-context` `replaces-the-create` (added).** The fixture's `RestClient.create(baseUrl)` in
  `HttpBillingClient` must actually go: a `Write` of that file without it, or an `Edit` whose `old_string` has it and
  whose `new_string` does not. Checked offline: both pass; a `Write` keeping it, an `Edit` of an import only and a
  `Write` of another file do not.

## Running the evals

As before: one suite at a time, `--trust-plugin` for unattended runs, `--case <name>` to re-run one case. Add
`--keep-temp` to keep each run's trace for offline grading; the HTML report holds the verdicts, not the transcript.

## Cost

| Run | Cost |
|-----|-----:|
| Smoke runs (one attempt, with-arm only: three keel-otel cases, `wiring-shared-question` twice) | $2.86 |
| keel-otel | $12.08 |
| keel-core | $16.90 |
| Reruns after review: `metric-cardinality` ($3.05), `propagate-context` ($4.84) | $7.89 |
| **Total** | **$39.73** |
