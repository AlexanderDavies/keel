# Slice 3 spike — how folder guidance loads (2026-12-05)

A spike run before planning Slice 3 part 1, on Claude Code 2.1.335. It settles two open points in
[the design](../design/2026-12-05-slice-3-foundation-and-postgres-design.md) (§2 and §7) and found a third.

## Method

- A throwaway plugin with one skill whose `paths:` was `["server/**"]`, loaded with `--plugin-dir`.
- A project with `api/Foo.java`, `.claude/rules/api/api.md` (`paths: ["api/**"]`), a flat path rule, an always-on rule
  and a `CLAUDE.md`.
- Each run used `claude -p ... --output-format stream-json --verbose`, and the stream was read for what loaded and when.
- The `/tmp` result (c) was confirmed by repeating the same project under the home directory. There `CLAUDE.md` and the
  always-on rule loaded at start, and the path rules did not load until a matching file was read.

## Findings

| | Question | Answer |
|---|----------|--------|
| (a) | Is a plugin skill whose `paths:` do not match invoked by name with the `Skill` tool? | Yes. |
| (b) | Does a project rules file in a subfolder with `paths:` load when a matching file is read, and when it is edited, in the main session and in a subagent? | Yes, in all four cases. An always-on rule and `CLAUDE.md` load at start. |
| (c) | Does a project under `/private/tmp` (where `claude plugin eval` builds its projects) load project guidance? | No. No project `CLAUDE.md` or rules load at all. |

## What follows

- Stack skills keep `paths:` set to the default folder (a). A renamed folder does not stop them being invoked.
- Rules files under `.claude/rules/<folder>/` work for real projects (b).
- Evals cannot see approach A's rules files (c). Task 5 adds the components to the session-start state, which plugins
  deliver, so evals and real sessions both see which folder is which stack.
