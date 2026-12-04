"""Stop: block once on keel-specs check errors, or ask for a checkpoint after many uncheckpointed edits."""
import time

from _common import DATA_DIR, cwd, emit, payload, run


def main() -> None:
    import keel_memory
    import keel_specs
    import keel_state

    data = payload()
    if data.get("stop_hook_active"):
        return
    root = keel_state.find_root(cwd(data))
    if root is None:
        return
    if (root / "docs" / "specs").is_dir():
        try:
            problems = [i for i in keel_specs.check(root) if i.level == "error"]
        except Exception as error:  # noqa: BLE001 - a gate that cannot run must not silently pass
            emit({"decision": "block", "reason": f"keel-specs check could not run: {error}"})
            return
        if problems:
            first = "; ".join(f"{i.path}: {i.message}" for i in problems[:3])
            emit({"decision": "block", "reason": f"keel-specs check: {len(problems)} error(s): {first}"})
            return
    session = str(data.get("session_id") or "unknown")
    edits = keel_memory.edits_since_checkpoint(root, DATA_DIR, session)
    if edits >= keel_memory.REMINDER_THRESHOLD:
        keel_memory.mark_reminded(DATA_DIR, session, time.time())
        emit({"decision": "block", "reason": (
            f"{edits} edits since the last checkpoint; run keel checkpoint with the current phase, step, "
            "next step and decisions.")})


run(main)
