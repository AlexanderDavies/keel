"""PreToolUse (Edit|Write|MultiEdit|NotebookEdit): stop direct edits to a capability spec while an active change has a delta for it."""
import re
from pathlib import Path

from _common import cwd, emit, payload, run

CAPABILITY = re.compile(r"^docs/specs/capabilities/([^/]+)/spec\.md$")


def main() -> None:
    import keel_scaffold
    import keel_specs

    data = payload()
    tool_input = data.get("tool_input") or {}
    file_path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not file_path:
        return
    start = cwd(data)
    target = Path(file_path)
    target = (target if target.is_absolute() else start / target).resolve()
    root = keel_scaffold.find_root(target.parent)
    if root is None:
        return
    try:
        rel = target.relative_to(root.resolve()).as_posix()
    except ValueError:
        return
    match = CAPABILITY.match(rel)
    if not match:
        return
    capability = match.group(1)
    where = None
    hint = ""
    for change in keel_specs._active_changes(root):
        if (change / "specs" / capability / "spec.md").exists():
            where = f"changes/{change.name}"
            break
    if where is None:
        elsewhere = keel_specs.active_deltas_elsewhere(root, capability)
        if elsewhere:
            branch, change = elsewhere[0].split(":", 1)
            where = f"changes/{change} on branch {branch}"
            hint = f" If {branch} is already merged, delete it (git branch -d {branch}) or archive the change there."
    if where is None:
        return
    emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"capabilities/{capability} has an active delta in {where}; edit the delta, "
            "or finish and archive that change first." + hint),
    }})


run(main)
