# Releasing and upgrading

## Channels

- `main` — where Keel is developed.
- `stable` — what every project follows (`.claude/settings.json`: `"ref": "stable"`, `"autoUpdate": true`).
- Tags `vX.Y.Z` mark each release; `CHANGELOG.md` describes them.

Plugin manifests carry **no** `version`, so projects follow commits on `stable`.

## Releasing

1. On `main`: `python3 -m unittest discover -s tests` and `scripts/validate-plugins.sh` pass.
2. The eval suites pass. They check that the lane skills trigger and hold under pressure, and (the `handoff-*`
   cases) that work started inside a Superpowers skill hands over to Keel: subagent-driven-development finishing →
   definition of done, keeping its rulings; writing-plans → a plan in `docs/plans/` and a Subagent-driven
   recommendation, then the stack implementer; brainstorming's opt-out → still `/keel-core:change-spec`; product
   design running on to add-component. Run them whenever a skill, agent, hook or the routing table changed since the
   last release, and always before moving `stable`. Run the suites one at a time: each copies its dependencies into
   `.eval-deps/`, and two runs at once overwrite each other's copies.

   ```bash
   scripts/eval.sh plugins/keel-core -j 3 --threshold 0.66 --trust-plugin
   scripts/eval.sh plugins/keel-spring-boot -j 3 --threshold 0.66 --trust-plugin
   scripts/eval.sh plugins/keel-postgres -j 3 --threshold 0.66 --trust-plugin
   scripts/eval.sh plugins/keel-otel -j 3 --threshold 0.66 --trust-plugin
   scripts/eval.sh plugins/keel-kafka -j 3 --threshold 0.66 --trust-plugin
   scripts/eval.sh plugins/keel-keycloak -j 3 --threshold 0.66 --trust-plugin
   scripts/eval.sh plugins/keel-ios -j 3 --threshold 0.66 --trust-plugin
   ```

   `scripts/eval.sh` copies each suite's dependencies (Superpowers from your installed copy, keel-core,
   keel-spring-boot for keel-postgres, keel-otel, keel-kafka, keel-keycloak and keel-ios, keel-postgres for keel-otel
   and keel-kafka, keel-otel for keel-kafka and keel-keycloak, keel-keycloak for keel-ios) into the git-ignored
   `plugins/<plugin>/.eval-deps/`, then runs `claude plugin eval` with
   `--scaffold --allow-tools Bash Write Edit` and any options you add. Each case runs 3 times with the plugins and 3
   times without. `--threshold 0.66` fails the command when a case's with-plugin score drops below 2/3; also check in
   the report that every case passed all its graders, including the plugin-fired indicators, in at least 2 of its 3
   with-plugin runs.

   `--trust-plugin` says you trust this checkout's plugins and eval cases. Unattended runs (no terminal to answer in,
   or `--json`) need it: without it `claude plugin eval` refuses a plugin folder it has not been told to trust. In a
   terminal you may leave it out and answer the prompt once instead. To re-run one case, pass `--case <name>`; a `*`
   pattern such as `wiring-*` works, a list of names does not.

   Runs use your own Claude credential. The HTML report is written under `plugins/<plugin>/evals/results/`
   (git-ignored) and, when your account supports it, also published to claude.ai as a private artifact; add
   `--no-publish` to keep it local. Compare against the last baseline in `docs/history/` (the first is
   `2026-11-24-eval-baseline.md`, the latest `2026-12-16-release-0.2.0-eval-baseline.md`) and record a new one when
   scores move. A failing case is fixed in the skill text, never by loosening its grader.
3. Update `CHANGELOG.md` (`## X.Y.Z — date`). Breaking changes bump the major version and include migration notes.
4. Tag and move `stable`:

```bash
git tag vX.Y.Z
git branch -f stable vX.Y.Z
git push origin main vX.Y.Z stable
```

## Forks and pinning

Everything that names the Keel source is configurable, so a fork or a pinned release works the same way.

- `keel new-project --keel-repo owner/name` sets the GitHub repository the project's CI installs `keel-specs` from. Without
  the flag the `KEEL_REPO` environment variable is used, then `AlexanderDavies/keel`.
- `keel new-project --keel-ref <ref>` sets the branch, tag or full 40-character commit SHA that CI installs. The default is
  `stable`. Both values are stored in `.keel/project.json` and rendered into `.github/workflows/keel.yml`; to change them
  later, edit `project.json` and run `keel upgrade`.
- Pin CI to a tag (for example `--keel-ref v0.1.0`) when you want CI to stay on a known release until you choose to move.
  A SHA is fetched with `git fetch --depth 1 origin <sha>` and `git checkout FETCH_HEAD`; a branch or tag uses
  `git clone --depth 1 --branch`.
- To make the editor follow a fork, set `repo` and `ref` for the `keel` marketplace in `.claude/settings.json`.
- Projects created before `keel_ref` existed are treated as `stable`.

## How projects receive it

Claude Code refreshes the marketplace in the background during a session (auto-update is on for `keel` in each
project's settings) and the new version loads on the next session or after `/reload-plugins`. Nothing to install.

## Upgrading Keel-owned blocks

Some project files carry Keel-owned blocks (root `CLAUDE.md`, docs READMEs, `.gitattributes`, component `CLAUDE.md`
and rules). When a release changes them, the session-start state says "Keel blocks out of date". Then:

1. `/keel-core:upgrade` runs `keel upgrade` for core files and each component's refresh skill
   (`/keel-spring-boot:refresh`).
2. Only content between markers changes; removed blocks are reported, not re-added. In `.keel/project.json`, each
   `stacks.<c>` gains the facts its stack has added since (never overwriting a recorded value).
3. Review the diff, run the gates, commit.

## Rolling back

```bash
git branch -f stable v<previous>
git push --force-with-lease origin stable
```

Projects pick up the previous release on their next update.
