"""Read the project's components map (.keel/project.json `components`, `stacks`, `wiring`)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import keel_scaffold

FALLBACK_SOURCE_DIRS = ["server", "app"]


def _values(root: Path) -> dict:
    try:
        return keel_scaffold.load_values(Path(root))
    except keel_scaffold.ScaffoldError:
        return {}


def components(root: Path) -> Dict[str, str]:
    """Component folder -> plugin id; {} when absent or not a dict."""
    found = _values(root).get("components")
    return dict(found) if isinstance(found, dict) else {}


def stacks(root: Path) -> Dict[str, dict]:
    """Component folder -> stack facts ({"kind", "wires"?}); {} when absent."""
    found = _values(root).get("stacks")
    if not isinstance(found, dict):
        return {}
    return {folder: facts for folder, facts in found.items() if isinstance(facts, dict)}


def source_dirs(root: Path) -> List[str]:
    """Component folders that exist; server and app when the project has none."""
    present = [folder for folder in components(root) if (Path(root) / folder).is_dir()]
    return present or list(FALLBACK_SOURCE_DIRS)


def _wiring_note(wiring: object, folder: str) -> str:
    if not isinstance(wiring, dict):
        return ""
    if folder in wiring:
        partner = wiring[folder]
        if partner:
            return f", wired to `{partner}/`"
        # A null entry is "just the component", unless another folder is wired to this one.
    for key, value in wiring.items():
        if value == folder:
            return f", wired to `{key}/`"
    return ", just the component" if folder in wiring else ""


def state_lines(root: Path) -> List[str]:
    """One line per component, for the session-start state."""
    wiring = _values(root).get("wiring")
    facts = stacks(root)
    lines = []
    for folder, plugin_id in components(root).items():
        kind = facts.get(folder, {}).get("kind")
        label = f"`{folder}/` {plugin_id}" + (f" ({kind})" if kind else "")
        lines.append(label + _wiring_note(wiring, folder))
    return lines


def wiring(root: Path) -> Dict[str, Optional[str]]:
    """Recorded wiring: infrastructure folder -> server folder (or None); {} when absent."""
    found = _values(root).get("wiring")
    return dict(found) if isinstance(found, dict) else {}


def _is_server(facts: dict) -> bool:
    return isinstance(facts.get("wires"), dict)


def _wired_servers(recorded: dict) -> set:
    return {value for value in recorded.values() if value}


def candidates(root: Path, folder: str) -> List[Tuple[str, str]]:
    """(partner folder, wire skill) pairs the folder could still be wired to; existing folders only."""
    root = Path(root)
    known = stacks(root)
    mine = known.get(folder)
    if mine is None:
        return []
    recorded = wiring(root)
    taken = _wired_servers(recorded)
    found = []
    if not _is_server(mine):
        if recorded.get(folder):
            return found
        for partner in components(root):
            theirs = known.get(partner, {})
            skill = theirs.get("wires", {}).get(mine.get("kind")) if _is_server(theirs) else None
            if skill and partner not in taken and (root / partner).is_dir():
                found.append((partner, skill))
        return found
    if recorded.get(folder) or folder in taken:
        return found
    for partner in components(root):
        theirs = known.get(partner, {})
        skill = mine["wires"].get(theirs.get("kind"))
        if skill and not _is_server(theirs) and not recorded.get(partner) and (root / partner).is_dir():
            found.append((partner, skill))
    return found


def record_wiring(root: Path, folder: str, partner: Optional[str]) -> None:
    """Store the answer under the infrastructure folder: {db: server}, or {folder: None} for "just the component"."""
    root = Path(root)
    values = keel_scaffold.load_values(root)
    comps, known, recorded = components(root), stacks(root), wiring(root)
    for name in (folder, partner):
        if name is not None and name not in comps:
            raise keel_scaffold.ScaffoldError(f"`{name}` is not a component of this project")
        if name is not None and not (root / name).is_dir():
            raise keel_scaffold.ScaffoldError(f"`{name}` is a component but its folder is missing")
    taken = _wired_servers(recorded)
    if partner is None:
        if recorded.get(folder) or folder in taken:
            raise keel_scaffold.ScaffoldError(f"`{folder}` is already wired")
        recorded.setdefault(folder, None)
    else:
        first, second = known.get(folder, {}), known.get(partner, {})
        if _is_server(first) == _is_server(second):
            raise keel_scaffold.ScaffoldError(f"`{folder}` and `{partner}` cannot be wired: one must be a server and the other infrastructure")
        server, database = (folder, partner) if _is_server(first) else (partner, folder)
        server_facts, database_facts = known[server], known[database]
        if database_facts.get("kind") not in server_facts["wires"]:
            raise keel_scaffold.ScaffoldError(f"`{server}` ({server_facts.get('kind')}) has no wiring for `{database}` ({database_facts.get('kind')})")
        if recorded.get(database) not in (None, server):
            raise keel_scaffold.ScaffoldError(f"`{database}` is already wired to `{recorded[database]}`")
        if server in taken and recorded.get(database) != server:
            owner = next(key for key, value in recorded.items() if value == server)
            raise keel_scaffold.ScaffoldError(f"`{server}` is already wired to `{owner}`")
        recorded[database] = server
        if recorded.get(server, 1) is None:
            del recorded[server]
    values["wiring"] = recorded
    (root / keel_scaffold.PROJECT_FILE).write_text(json.dumps(values, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _register(sub: "argparse._SubParsersAction") -> None:
    cmd = sub.add_parser("wiring", help="wiring candidates and the recorded wiring answer")
    actions = cmd.add_subparsers(dest="wiring_action", required=True)
    found = actions.add_parser("candidates", help="print `<partner> <skill>` for each possible partner")
    found.add_argument("folder")
    record = actions.add_parser("record", help="record what a component is wired to")
    record.add_argument("folder")
    target = record.add_mutually_exclusive_group(required=True)
    target.add_argument("--to", dest="partner", help="the partner folder")
    target.add_argument("--none", action="store_true", help="just the component, wired to nothing")
    for each in (found, record):
        each.add_argument("--root", help="project root (default: the Keel project containing the current folder)")


def _run(args: argparse.Namespace) -> int:
    root = keel_scaffold.resolve_root(args.root)
    if args.wiring_action == "candidates":
        for partner, skill in candidates(root, args.folder):
            print(f"{partner} {skill}")
        return 0
    record_wiring(root, args.folder, None if args.none else args.partner)
    if args.none:
        print(f"RECORDED {args.folder}: just the component")
    else:
        first_is_server = _is_server(stacks(root).get(args.folder, {}))
        database, server = (args.partner, args.folder) if first_is_server else (args.folder, args.partner)
        print(f"WIRED {database} \u2192 {server}")
    return 0


keel_scaffold.extra_command("wiring", _register, _run)
