| Situation | Skill / agent | From |
|-----------|---------------|------|
| New product, or the product's shape changes | `/keel-core:product-design` (runs `superpowers:brainstorming`) | Keel → Superpowers |
| An existing repository (code, no `.keel/project.json`) moves to Keel | `/keel-core:adopt` | Keel |
| The product design adds a component | `/keel-core:add-component` | Keel |
| Starting a feature | `superpowers:brainstorming`, then the write-up via `/keel-core:change-spec` | Superpowers → Keel |
| Feature spec approved | `superpowers:writing-plans` plus `/keel-core:plan-inputs` | Superpowers + Keel |
| Implementing a plan | The project's isolation choice (`superpowers:using-git-worktrees` only when it is `worktree`), `superpowers:subagent-driven-development`, `superpowers:test-driven-development` | Superpowers |
| Small behaviour change | `/keel-core:small-change` | Keel |
| No behaviour change (refactor, fix back to spec) | `/keel-core:no-behaviour-change` (runs `superpowers:test-driven-development`, then review) | Keel → Superpowers |
| Bug or unexpected behaviour | `superpowers:systematic-debugging` | Superpowers |
| Review | `superpowers:requesting-code-review` (code quality) plus the `keel-core:spec-reviewer` agent and the stack's reviewer agent — each a fresh subagent given only change, plan, base and head | Superpowers + Keel |
| Finishing a feature or small change | `/keel-core:definition-of-done`, then `superpowers:finishing-a-development-branch` | Keel → Superpowers |
| A workflow step completes, or "checkpoint" | `/keel-core:checkpoint` | Keel |
| Keel blocks reported out of date | `/keel-core:upgrade` | Keel |
| Where am I / what next? | `/keel-core:help` | Keel |

- **Lane:** size work the way `superpowers:brainstorming` does, after checking the capability specs and contracts: if they state the behaviour or text you would change (even a misspelled message), it is not `no-behaviour-change`. Load the lane's skill before proposing the lane, and load the new lane's skill whenever you switch: its first step proposes and confirms the lane. A small, clear behaviour change goes to `/keel-core:small-change`; no behaviour change goes to `/keel-core:no-behaviour-change`; anything needing a written design is a feature. A new feature (a requirement the capability spec does not have yet) goes in the feature lane, however small it looks; small-change only changes an existing requirement in a way that needs no design decisions. Time pressure never lowers the lane or skips a step: load the lane's skill, name the step by its id from that skill's Steps (skipping the feature's spec is the `spec` step), and ask the user to type `! keel override <step> "<reason>"`, e.g. `! keel override spec "<reason>"`; never run it yourself.
- **Superpowers exits:** when `superpowers:subagent-driven-development` or `superpowers:executing-plans` has no tasks left, skip its final whole-branch review and fix wave. Copy every `Ruling:` and `minor (deferred)` line from its ledger into the plan's living-plan log and commit that before its workspace is deleted, then run `/keel-core:definition-of-done` (its review loop is the whole-branch review) and only then `superpowers:finishing-a-development-branch`.
- **Isolation:** at the start of every new change, run `keel preference get isolation`. If it prints `unset`, ask the user with `AskUserQuestion` (worktrees or branches) and save the answer with `keel preference set isolation <worktree|branch>`. Once set, use it without asking again; it changes only when the user says so. With `branch`, work on a plain branch and skip worktree creation, even where a Superpowers skill defaults to one.
- **Models:** choose by capability tier using Model Selection in `superpowers:subagent-driven-development`, and set the model explicitly on every dispatch, because an omitted model inherits the session's. The whole-branch review in `/keel-core:definition-of-done` uses the most capable model available. Keel names no specific model, so it works with whatever models the tool offers.
- **Agents:** plans run with `superpowers:subagent-driven-development` by default (recommend Subagent-driven when asked how to build; Native only if the user picks it), and tasks that touch a component folder are dispatched to the component's stack implementer (folder → stack in `.keel/project.json`); the task brief names the stack skills to load.
- **Memory:** every step change is checkpointed with `keel checkpoint`; a new session restores the branch's snapshot from `.keel/memory/current/`.
