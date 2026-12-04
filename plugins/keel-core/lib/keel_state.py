"""Project state for the Keel router: what the session-start hook and `keel state` tell Claude."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import keel_memory
import keel_preferences
import keel_scaffold

WORKFLOW_MARKER = keel_scaffold.WORKFLOW_MARKER
ISOLATION_LABELS = {"worktree": "worktrees", "branch": "branches"}
ISOLATION_UNSET = "not set — ask the user at the start of the next change"


@dataclass
class State:
    is_keel_project: bool
    active_changes: List[str] = field(default_factory=list)
    next_feature: Optional[str] = None
    isolation: Optional[str] = None
    pending_upgrade: List[str] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8", errors="replace")


find_root = keel_scaffold.find_root


def _next_feature(roadmap: Path) -> Optional[str]:
    for line in _read(roadmap).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.strip().startswith("|") or len(cells) < 2:
            continue
        if cells[0].lower() == "feature" or set("".join(cells)) <= set("-: "):
            continue
        if "✅" not in cells[-1]:
            return f"{cells[0]} — {cells[1]}"
    return None


def _component_assets(plugin_root: Path, plugin_id: str) -> Optional[Path]:
    """A stack plugin's `assets/component`, found next to keel-core (repo layout) or in the plugin cache."""
    name = str(plugin_id).split("@")[0]
    plugin_root = Path(plugin_root).resolve()
    candidates = [plugin_root.parent / name]
    cache = plugin_root.parent.parent / name
    if cache.is_dir():
        candidates += sorted((p for p in cache.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)
    for candidate in candidates:
        if (candidate / "assets" / "component").is_dir():
            return candidate / "assets" / "component"
    return None


def _component_sources(root: Path, plugin_root: Path, component_assets: Optional[Dict[str, Path]]):
    try:
        components = keel_scaffold.load_values(root).get("components") or {}
    except keel_scaffold.ScaffoldError:
        return []
    sources = []
    for name, plugin_id in (components.items() if isinstance(components, dict) else []):
        assets = (component_assets or {}).get(name) or _component_assets(plugin_root, plugin_id)
        if assets is not None:
            sources += keel_scaffold.component_sources(root, name, Path(assets))
    return sources


def project_state(root: Path, plugin_root: Path, component_assets: Optional[Dict[str, Path]] = None) -> State:
    root = Path(root)
    claude = root / "CLAUDE.md"
    is_keel = (root / keel_scaffold.PROJECT_FILE).exists() or (claude.exists() and WORKFLOW_MARKER in _read(claude))
    result = State(is_keel_project=is_keel)
    if not is_keel:
        return result
    if (root / keel_scaffold.PROJECT_FILE).exists():
        try:
            keel_scaffold.load_values(root)
        except keel_scaffold.ScaffoldError as error:
            result.problems.append(str(error))
    changes = root / "docs" / "specs" / "changes"
    try:
        if changes.is_dir():
            result.active_changes = sorted(p.name for p in changes.iterdir()
                                           if p.is_dir() and p.name not in ("archive", "_templates"))
    except OSError as error:
        result.problems.append(f"could not list changes: {error}")
    try:
        result.isolation = keel_preferences.get_isolation(root)
    except keel_scaffold.ScaffoldError as error:
        result.problems.append(str(error))
    roadmap = root / "docs" / "specs" / "roadmap.md"
    try:
        if roadmap.exists():
            result.next_feature = _next_feature(roadmap)
    except OSError as error:
        result.problems.append(f"could not read roadmap: {error}")
    try:
        assets = Path(plugin_root) / "assets"
        try:
            values = keel_scaffold.load_values(root)
        except keel_scaffold.ScaffoldError:
            values = {}
        sources = keel_scaffold.project_sources(root, assets) + _component_sources(root, plugin_root,
                                                                                    component_assets)
        for project_file, template, routing in sources:
            if project_file.exists() and template.name != "settings.json":
                stale = keel_scaffold.stale_blocks(_read(project_file), _read(template), routing, values)
                if stale:
                    result.pending_upgrade.append(f"{project_file.relative_to(root)} ({', '.join(stale)})")
    except (OSError, keel_scaffold.ScaffoldError) as error:
        result.problems.append(f"could not compare Keel blocks: {error}")
    return result


def router_text(current: State, routing: str, memory: str = "") -> str:
    lines = ["Keel project state:",
             f"- Active changes: {', '.join(current.active_changes) or 'none'}",
             f"- Next roadmap feature: {current.next_feature or 'none recorded'}",
             f"- Change isolation: {ISOLATION_LABELS.get(current.isolation, ISOLATION_UNSET)}"]
    if current.pending_upgrade:
        lines.append(f"- Keel blocks out of date: {'; '.join(current.pending_upgrade)} — run /keel-core:upgrade")
    lines += [f"- Problem: {p}" for p in current.problems]
    lines += ["", "Keel + Superpowers routing:", "", routing.strip()]
    if memory.strip():
        lines += ["", "Session memory restored from .keel/memory:", "", memory.strip()]
    return "\n".join(lines) + "\n"


def context_for(start: Path, plugin_root: Path) -> str:
    """Router text for the Keel project containing `start`, or "" outside a Keel project."""
    root = find_root(start)
    if root is None:
        return ""
    try:
        current = project_state(root, plugin_root)
    except Exception as error:  # noqa: BLE001 - state is best effort; routing and memory must still be shown
        current = State(is_keel_project=True, problems=[f"could not read project state: {error}"])
    routing_file = Path(plugin_root) / "assets" / "routing.md"
    routing = _read(routing_file) if routing_file.exists() else ""
    return router_text(current, routing, keel_memory.read_memory(root))


def _register(sub: "argparse._SubParsersAction") -> None:
    cmd = sub.add_parser("state", help="show project state, routing and session memory")
    cmd.add_argument("--root", help="project root (default: the Keel project containing the current folder)")


def _run(args: argparse.Namespace) -> int:
    plugin_root = Path(__file__).resolve().parent.parent
    text = context_for(Path(args.root) if args.root else Path.cwd(), plugin_root)
    print(text if text else "Not a Keel project (no .keel/project.json). Run /keel-core:new-project to create one.")
    return 0


keel_scaffold.extra_command("state", _register, _run)
