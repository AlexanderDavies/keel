# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue. Use GitHub private vulnerability reporting on
`AlexanderDavies/keel`: open the repository's **Security** tab, choose **Report a vulnerability**, and describe the
problem and how to reproduce it. You will get a reply as soon as the maintainer can read it. Please allow time for a fix
before disclosing publicly.

## What Keel runs on your machine

Keel is a set of Claude Code plugins. Installing it lets the hooks below run inside your Claude Code sessions, so this is
what each one does. Each is a Python 3 script (standard library only, plus Keel's own libraries in `plugins/keel-core/lib/`) started as `python3 <script>`. None of them opens a
network connection, imports a networking module, or sends data anywhere. The one place a network request can happen
indirectly is `workflow_guard.py` calling the `gh` command you already have installed (see below).

### keel-core (`plugins/keel-core/hooks/hooks.json`)

| Event (matcher) | Script | What it does | Reads | Writes |
|---|---|---|---|---|
| `SessionStart` (startup, resume, clear, compact) | `session_start.py` | Adds the routing table, the project state and the recent session memory to the session context | `.keel/`, `docs/specs/`, the plugin's own assets, local git config (`git config --local --get`) | nothing |
| `PreToolUse` (Edit, Write) | `capability_guard.py` | Denies a direct edit of `docs/specs/capabilities/<name>/spec.md` while an active change has a delta for that capability | the file path being edited, `docs/specs/changes/` | nothing |
| `PreToolUse` (Edit, Write, MultiEdit, NotebookEdit, Bash) | `workflow_guard.py` | Denies a few workflow-breaking actions: lowering a recorded lane, writing `.keel/overrides/` or `.keel/evidence/`, and `git push`, `git merge`, `gh pr create` or `gh pr merge` that fail `keel gate`. Anything it cannot parse, and any failure, is allowed silently | the command or file path, `.keel/`, git state through `git` | temporary git worktree metadata, only while it judges a push, merge or PR whose head is not the checked-out commit: a temp directory (`mkdtemp`) and `.git/worktrees/` entries, removed again in the same call |
| `PostToolUse` (Edit, Write) | `edit_counter.py` | Counts edits in a Keel project so the Stop hook can ask for a checkpoint | the session id | a small counter file under the plugin data directory (`CLAUDE_PLUGIN_DATA`, else `~/.claude/plugins/data/keel-core-keel`) |
| `Stop` | `stop_check.py` | Blocks once if `keel-specs check` reports errors, or asks for a checkpoint after many uncheckpointed edits | `docs/specs/`, `.keel/memory/`, the counter file | a reminder marker under the plugin data directory |

Subprocesses, by hook (all run `git` or `gh` with a timeout, in your project directory, and fail closed or silent):

- `session_start.py`: read-only `git symbolic-ref --short -q HEAD`, `git worktree list --porcelain`,
  `git rev-parse --show-toplevel`, `git for-each-ref refs/heads`, `git show <ref>:<path>` and
  `git config --local --get` (the saved isolation preference).
- `capability_guard.py`: read-only `git rev-parse`, `git for-each-ref`, `git merge-base --is-ancestor`,
  `git ls-tree` and `git show`, to find active changes on other branches.
- `edit_counter.py`: none.
- `stop_check.py`: read-only `git rev-parse`, `git cat-file`, `git diff`, `git show`, `git for-each-ref`
  and `git ls-tree`, used by the spec check and the memory restore.
- `workflow_guard.py`: read-only `git rev-parse`, `git config` (reads only: `branch.<name>.merge`,
  `branch.<name>.remote`, `push.default`), `git merge-base`, `git symbolic-ref`, `git show`, `git cat-file`,
  `git ls-tree`, `git diff`, `git log` and `git for-each-ref` (the gate); and, only when the gate must judge a commit other than the
  checked-out one, `git worktree add --detach`, `git worktree remove --force` and `git worktree prune` on a temporary
  directory (the write described in the table). For `gh pr merge` and `gh pr create` on a pull request number or URL it
  runs `gh pr view <pr> --json headRefName`. That is the `gh` CLI using your own GitHub login, which contacts GitHub; Keel
  itself makes no request and handles no token. If `gh` fails, the guard allows the command.

### keel-spring-boot (`plugins/keel-spring-boot/hooks/hooks.json`)

| Event (matcher) | Script | What it does | Reads | Writes |
|---|---|---|---|---|
| `PreToolUse` (Edit or Write on `**/server/**`) | `digest.py` | Adds a short list of server rules to the context, once per session and agent | the file path, whether the folder is a Keel project | an empty marker file under the plugin data directory (`~/.claude/plugins/data/keel-spring-boot-keel`) |

### Other things Keel does

- The `keel` command (`plugins/keel-core/bin/keel`) and `keel-specs` run only when you or Claude invoke them. They write
  inside the project (`.keel/`, `docs/specs/`, scaffolded files) and run `git`.
- The generated project's GitHub Actions workflow (`.github/workflows/keel.yml`) clones the Keel repository (at the ref in
  `.keel/project.json`) on the CI runner and calls the GitHub API for merged-PR detection. That runs in your CI, not in
  your editor.
- The Gradle wrapper in the generated Spring Boot skeleton downloads Gradle from `services.gradle.org` the first time you
  build, as any Gradle wrapper does.

If you find a hook doing something this page does not say, that is a bug worth reporting.
