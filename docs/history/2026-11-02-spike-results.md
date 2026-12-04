# Spike results — guidance mechanisms (Slice 0)

- **Date:** 2026-11-02 · Claude Code CLI, `claude -p --plugin-dir`, `--permission-mode acceptEdits`
- **Method:** each mechanism carried a unique marker token; the session (or subagent) listed every `NONCE-` token in
  its own context after editing `server/Foo.java`. An `InstructionsLoaded` + `SessionStart` + `PreToolUse` logging
  hook recorded what loaded, with `agent_type` for subagent calls.

| Mechanism | Main session | General-purpose subagent | Named plugin agent (`spike:server-implementer`) |
|-----------|:-:|:-:|:-:|
| `SessionStart` additionalContext (`NONCE-START`) | ✅ | ❌ | ❌ |
| Path-scoped plugin skill, `paths: ["server/**"]` (`NONCE-SKILL`) | ✅ | ✅ (subagent invoked the skill itself) | ✅ |
| Sub-folder `server/CLAUDE.md` (`NONCE-SUBCLAUDE`) | ✅ | ✅ | ✅ |
| Path-scoped `.claude/rules/server.md` (`NONCE-RULE`) | ✅ | ✅ | ✅ |
| `PreToolUse` additionalContext on Read/Edit `server/**` (`NONCE-HOOK`) | ✅ | ✅ | ✅ |
| Agent body (`NONCE-AGENT`) | — | — | ✅ |
| Controller follows a routing rule to the named agent | — | — | ✅ ("dispatched to spike:server-implementer") |

`InstructionsLoaded` log (named-agent run): root `CLAUDE.md` + `SessionStart` at startup; then, inside the agent,
`PreToolUse Read` → `server/CLAUDE.md` → `.claude/rules/server.md` → `PreToolUse Edit`. Rules load on the Read that
must precede an Edit.

## Rulings

- Layers 2–5 of the design's guidance table fire in main sessions and subagents; **no fallbacks needed**.
- `SessionStart` context does not reach subagents (expected). The router text and memory restore therefore serve
  the main session; subagents get workflow rules through root `CLAUDE.md` (which carries the routing block) and
  their task brief.
- Not tested: whether a subagent definition's `skills:` preload uses the bare or plugin-namespaced name (both were
  listed; the skill arrived either way). Keel agents list the namespaced form `keel-spring-boot:<skill>`; Task 7's
  layout test checks names exist.
