"""PreToolUse (Edit|Write|MultiEdit in an iOS app component folder): add the rules digest once per session."""
import json
import os
import sys
from pathlib import Path

DIGEST = """iOS app rules (keel-ios; full rules in its skills, listed in this component's rules file ios.md):
- Layers are compiled: App -> Feature -> Data -> Foundation, <App>UI at Foundation level; scripts/check-layers enforces it.
- Packages are <App><Layer><Feature>; type suffixes (View, ViewModel, Route, Router, Repository, Client, ...) match files.
- Swift 6, complete concurrency: actors own stateful infrastructure; UI types are @MainActor, written explicitly.
- Constructor injection from one composition root; no singletons, no .shared, no try! at startup.
- Dumb views; @MainActor @Observable view models (never ObservableObject); display mappers; enum routes.
- One Client per API with timeouts; the {data, errors, traceId} envelope; retry idempotent calls only; X-App-Version.
- Accessible and localized from the first screen: labels, Dynamic Type, String Catalogs, accessibility audit.
- os.Logger with privacy, ids only, traceId on failures; never print().
- Swift Testing on fakes, no backend; scenario tests tagged spec:<capability>/<scenario-slug>.
- ./scripts/coverage.sh in this component must pass (>= 90% coverage) before work is reported done."""

PLUGIN_PREFIX = "keel-ios@"


def is_xcodegen_app(folder: Path) -> bool:
    return (folder / "project.yml").is_file() and (folder / "Packages").is_dir()


def in_ios_component(file_path: str, cwd: str) -> bool:
    """True when file_path lies in a folder that .keel/project.json maps to keel-ios, or in an unmapped top-level
    folder of a Keel project that is an XcodeGen app (project.yml beside Packages/)."""
    here = Path(cwd).resolve()
    target = Path(file_path)
    target = (target if target.is_absolute() else here / target).resolve()
    for folder in [here, *here.parents]:
        config = folder / ".keel" / "project.json"
        if not config.exists():
            continue
        try:
            project = json.loads(config.read_text())
        except (OSError, ValueError):
            return False
        found = project.get("components") if isinstance(project, dict) else None
        if not isinstance(found, dict):
            return False
        try:
            parts = target.relative_to(folder).parts
        except ValueError:
            return False
        if len(parts) < 2:
            return False
        plugin = found.get(parts[0])
        if plugin is None:
            return is_xcodegen_app(folder / parts[0])
        return isinstance(plugin, str) and plugin.startswith(PLUGIN_PREFIX)
    return False


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    file_path = str((data.get("tool_input") or {}).get("file_path") or "")
    if not in_ios_component(file_path, str(data.get("cwd") or os.getcwd())):
        return
    # Subagents share the parent's session_id but carry their own agent_id; each agent sees the digest once.
    key = f'{data.get("session_id") or "unknown"}-{data.get("agent_id") or "main"}'
    session = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in key)
    data_dir = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".claude" / "plugins" / "data" / "keel-ios-keel")
    marker = data_dir / "digest-seen" / session
    if marker.exists():
        return
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("1\n")
    sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": DIGEST}}))


try:
    main()
except Exception:  # noqa: BLE001 - a hook must never break the session
    pass
sys.exit(0)
