"""PostToolUse (Edit|Write|MultiEdit|NotebookEdit): count edits per session so the Stop hook can ask for a checkpoint."""
import time

from _common import DATA_DIR, cwd, payload, run


def main() -> None:
    import keel_memory
    import keel_state

    data = payload()
    if keel_state.find_root(cwd(data)) is not None:
        keel_memory.record_edit(DATA_DIR, str(data.get("session_id") or "unknown"), time.time())


run(main)
