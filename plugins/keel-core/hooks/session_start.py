"""SessionStart: inject the Keel routing table, project state and restored session memory."""
from _common import PLUGIN_ROOT, cwd, emit, payload, run


def main() -> None:
    import keel_state

    text = keel_state.context_for(cwd(payload()), PLUGIN_ROOT)
    if text:
        emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}})


run(main)
