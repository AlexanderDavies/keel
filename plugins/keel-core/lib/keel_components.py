"""Read the project's components map (.keel/project.json `components`, `stacks`, `wiring`, `shared`, `calls`)."""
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
    """Component folder -> stack facts ({"kind", "wires"?, "role"?, ...}); {} when absent."""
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


def _clients_note(root: Path, clients: List[str]) -> str:
    present = [client for client in clients if (root / client).is_dir()]
    return ", clients: " + ", ".join(present) if present else ", just the component"


def _calls_note(called: Dict[str, Optional[str]], folder: str) -> str:
    if folder not in called:
        return ""
    return f", calls `{called[folder]}/`" if called[folder] else ", just the component"


def _called_by_note(called: Dict[str, Optional[str]], folder: str) -> str:
    apps = sorted(app for app, server in called.items() if server == folder)
    return ", called by " + ", ".join(f"`{app}/`" for app in apps) if apps else ""


def state_lines(root: Path) -> List[str]:
    """One line per component, for the session-start state."""
    root = Path(root)
    wiring = _values(root).get("wiring")
    facts, recorded, called = stacks(root), shared(root), calls(root)
    comps = components(root)
    lines = []
    for folder, plugin_id in comps.items():
        kind = facts.get(folder, {}).get("kind")
        label = f"`{folder}/` {plugin_id}" + (f" ({kind})" if kind else "")
        if folder in recorded:
            note = _clients_note(root, recorded[folder])
        elif is_app(facts.get(folder, {})):
            note = _calls_note(called, folder)
        else:
            note, called_by = _wiring_note(wiring, folder), _called_by_note(called, folder)
            if called_by and note == ", just the component":
                note = ""  # called by an app: not "just the component"
            note += called_by
        for owner in comps:
            if folder in recorded.get(owner, []):
                note += f", {facts.get(owner, {}).get('client_label', 'client of')} `{owner}/`"
        lines.append(label + note)
    return lines


def wiring(root: Path) -> Dict[str, Optional[str]]:
    """Recorded wiring: infrastructure folder -> server folder (or None); {} when absent."""
    found = _values(root).get("wiring")
    return dict(found) if isinstance(found, dict) else {}


def calls(root: Path) -> Dict[str, Optional[str]]:
    """Recorded calls: app folder -> the server folder it calls (or None); {} when absent ("no calls")."""
    found = _values(root).get("calls")
    return dict(found) if isinstance(found, dict) else {}


def shared(root: Path) -> Dict[str, List[str]]:
    """Recorded shared wiring: shared folder -> client folders ([] = just the component); {} when absent."""
    found = _values(root).get("shared")
    if not isinstance(found, dict):
        return {}
    return {folder: [client for client in clients if isinstance(client, str)]
            for folder, clients in found.items() if isinstance(clients, list)}


def is_shared(facts: dict) -> bool:
    return facts.get("role") == "shared"


def is_app(facts: dict) -> bool:
    """An app (`role: "app"`): it calls one server (`calls`) and joins shared components through its `wires`; it is
    neither a server nor infrastructure, so the one-to-one database wiring never sees it."""
    return facts.get("role") == "app"


def _is_server(facts: dict) -> bool:
    return isinstance(facts.get("wires"), dict) and not is_shared(facts) and not is_app(facts)


def _is_infrastructure(facts: dict) -> bool:
    return not _is_server(facts) and not is_shared(facts) and not is_app(facts)


# Shared kinds an app joins only through the server it calls: its sign-in client needs that server's audience.
SERVER_GATED_KINDS = frozenset({"keycloak"})


def client_skill(shared_facts: dict, client_facts: dict) -> Optional[str]:
    """How a component connects to a shared one: a server's or an app's wire skill, "(receiver)" for infrastructure
    or another shared component whose kind the shared stack has a receiver for, or None."""
    kind = shared_facts.get("kind")
    if _is_server(client_facts) or is_app(client_facts):
        wires = client_facts.get("wires")
        return wires.get(kind) if isinstance(wires, dict) else None
    receivers = shared_facts.get("receivers")
    if isinstance(receivers, dict) and client_facts.get("kind") in receivers:
        return "(receiver)"
    return None


PLUGIN_FACTS = ("receivers", "client_alerts")


def _with_plugin_facts(facts: dict, assets: Optional[Path]) -> dict:
    merged = dict(facts)
    if assets is None:
        return merged
    try:
        plugin = keel_scaffold.stack_facts(assets)
    except keel_scaffold.ScaffoldError:
        return merged
    merged.update({key: plugin[key] for key in PLUGIN_FACTS if key in plugin})
    return merged


def shared_stack_facts(root: Path, folder: str) -> dict:
    """A shared folder's recorded facts with `receivers` and `client_alerts` from its plugin's stack.json when the
    plugin's assets are found (so a record from before the plugin added a receiver still offers it); the record
    alone otherwise."""
    root = Path(root)
    plugin_id = components(root).get(folder)
    assets = keel_scaffold.stack_assets(keel_scaffold.CORE_ROOT, plugin_id) if plugin_id else None
    return _with_plugin_facts(stacks(root).get(folder, {}), assets)


def _known(root: Path) -> Dict[str, dict]:
    """stacks(root), with each shared folder's facts from shared_stack_facts."""
    return {folder: shared_stack_facts(root, folder) if is_shared(facts) else facts
            for folder, facts in stacks(root).items()}


def owner_of(known: Dict[str, dict], a: str, b: str) -> Optional[Tuple[str, str]]:
    """(owner, client) for two folders: the shared one when only one is shared; between two shared ones, the one whose
    `receivers` lists the other's kind; None otherwise. `known` should come from shared_stack_facts for shared folders."""
    first, second = known.get(a, {}), known.get(b, {})
    if is_shared(first) != is_shared(second):
        return (a, b) if is_shared(first) else (b, a)
    if not is_shared(first) or a == b:
        return None
    for owner, client in ((a, b), (b, a)):
        receivers = known[owner].get("receivers")
        if isinstance(receivers, dict) and known[client].get("kind") in receivers:
            return owner, client
    return None


def _wired_servers(recorded: dict) -> set:
    return {value for value in recorded.values() if value}


def _gate_open(root: Path, known: Dict[str, dict], recorded: Dict[str, List[str]], shared_folder: str,
               client: str, joining: Tuple[str, ...] = ()) -> bool:
    """False when `client` is an app and `shared_folder` a server-gated kind (`iam`) that the server the app calls is
    not a client of (recorded, or among `joining`); True otherwise."""
    if not is_app(known.get(client, {})) or known.get(shared_folder, {}).get("kind") not in SERVER_GATED_KINDS:
        return True
    server = calls(root).get(client)
    return bool(server) and (server in recorded.get(shared_folder, []) or server in joining)


def gate_message(shared_folder: str, app: str) -> str:
    return f"`{shared_folder}` is offered once `{app}` calls a server that signs in via `{shared_folder}`"


def gated_out(root: Path, app: str) -> List[str]:
    """Shared folders an app could join through its `wires` but is not offered yet, because its server has not."""
    root = Path(root)
    known, recorded = _known(root), shared(root)
    mine = known.get(app, {})
    if not is_app(mine):
        return []
    return [partner for partner in components(root)
            if partner != app and is_shared(known.get(partner, {})) and client_skill(known[partner], mine)
            and app not in recorded.get(partner, []) and (root / partner).is_dir()
            and not _gate_open(root, known, recorded, partner, app)]


def candidates(root: Path, folder: str) -> List[Tuple[str, str]]:
    """(partner folder, wire skill) pairs the folder could still be wired to; existing folders only."""
    root = Path(root)
    known = _known(root)
    mine = known.get(folder)
    if mine is None:
        return []
    recorded = shared(root)
    if is_shared(mine):
        found = _client_candidates(root, folder, known, recorded)
    elif is_app(mine):
        found = _call_candidates(root, folder, known, mine)
    else:
        found = _one_to_one_candidates(root, folder, known, mine)
    for partner in components(root):
        if partner == folder:
            continue
        theirs = known.get(partner, {})
        skill = client_skill(theirs, mine) if is_shared(theirs) else None
        if (skill and folder not in recorded.get(partner, []) and (root / partner).is_dir()
                and _gate_open(root, known, recorded, partner, folder)):
            found.append((partner, skill))
    return found


def _call_candidates(root: Path, app: str, known: Dict[str, dict], mine: dict) -> List[Tuple[str, str]]:
    """(server folder, skill) pairs an app that calls no server yet could call: servers of a kind in its `calls`."""
    if calls(root).get(app):
        return []
    wanted = mine.get("calls") if isinstance(mine.get("calls"), dict) else {}
    found = []
    for partner in components(root):
        theirs = known.get(partner, {})
        skill = wanted.get(theirs.get("kind")) if _is_server(theirs) else None
        if skill and (root / partner).is_dir():
            found.append((partner, skill))
    return found


def _client_candidates(root: Path, folder: str, known: Dict[str, dict],
                        recorded: Dict[str, List[str]]) -> List[Tuple[str, str]]:
    """(client folder, skill) pairs a shared folder could still record as its own clients."""
    found = []
    for partner in components(root):
        skill = client_skill(known[folder], known.get(partner, {}))
        if (skill and partner not in recorded.get(folder, []) and (root / partner).is_dir()
                and _gate_open(root, known, recorded, folder, partner)):
            found.append((partner, skill))
    return found


def _one_to_one_candidates(root: Path, folder: str, known: Dict[str, dict], mine: dict) -> List[Tuple[str, str]]:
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
        if skill and _is_infrastructure(theirs) and not recorded.get(partner) and (root / partner).is_dir():
            found.append((partner, skill))
    return found


def record_wiring(root: Path, folder: str, partner: Optional[str]) -> None:
    """Store the answer under the infrastructure folder: {db: server}, or {folder: None} for "just the component".

    When either folder is an app, the answer is what the app calls (record_calls)."""
    root = Path(root)
    values = keel_scaffold.load_values(root)
    comps, known, recorded = components(root), stacks(root), wiring(root)
    for name in (folder, partner):
        if name is not None:
            _check_folder(root, comps, name)
            if is_shared(known.get(name, {})):
                raise keel_scaffold.ScaffoldError(f"`{name}` is a shared component: record its clients with record_shared")
    if is_app(known.get(folder, {})) or (partner is not None and is_app(known.get(partner, {}))):
        app, server = (folder, partner) if is_app(known.get(folder, {})) else (partner, folder)
        record_calls(root, app, server)
        return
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


def record_calls(root: Path, app: str, server: Optional[str]) -> None:
    """Store what an app calls under project.json `calls`: {app: server}, or {app: None} for "just the component".

    An app calls at most one server; a server may be called by any number of apps and keeps its own `wiring`."""
    root = Path(root)
    values = keel_scaffold.load_values(root)
    comps, known, called = components(root), stacks(root), calls(root)
    for name in (app, server):
        if name is not None:
            _check_folder(root, comps, name)
    mine = known.get(app, {})
    if not is_app(mine):
        raise keel_scaffold.ScaffoldError(f"`{app}` is not an app")
    if called.get(app):
        raise keel_scaffold.ScaffoldError(f"`{app}` already calls `{called[app]}`")
    if server is None:
        called.setdefault(app, None)
    else:
        theirs = known.get(server, {})
        if not _is_server(theirs):
            what = "an app" if is_app(theirs) else "a shared component" if is_shared(theirs) else "infrastructure"
            raise keel_scaffold.ScaffoldError(f"`{app}` cannot call `{server}`: `{server}` is {what}; "
                                              "an app calls a server")
        wanted = mine.get("calls") if isinstance(mine.get("calls"), dict) else {}
        if theirs.get("kind") not in wanted:
            raise keel_scaffold.ScaffoldError(f"`{app}` ({mine.get('kind')}) has no call wiring for `{server}` "
                                              f"({theirs.get('kind')})")
        called[app] = server
    values["calls"] = called
    (root / keel_scaffold.PROJECT_FILE).write_text(json.dumps(values, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _check_folder(root: Path, comps: Dict[str, str], name: str) -> None:
    if name not in comps:
        raise keel_scaffold.ScaffoldError(f"`{name}` is not a component of this project")
    if not (root / name).is_dir():
        raise keel_scaffold.ScaffoldError(f"`{name}` is a component but its folder is missing")


def _check_shared(root: Path, comps: Dict[str, str], known: Dict[str, dict], name: str) -> None:
    _check_folder(root, comps, name)
    if not is_shared(known.get(name, {})):
        raise keel_scaffold.ScaffoldError(f"`{name}` is not a shared component")


def record_shared(root: Path, shared_folder: str, clients: List[str],
                  assets: Optional[Path] = None) -> Tuple[List[str], List[str]]:
    """Append clients to a shared folder's list ([] = just the component); returns (clients added, render report).

    Then re-renders the blocks of the shared stack's `block_files` from the record (files only, no Docker; its
    CLAUDE.md and rules wait for `keel upgrade`). `assets` is the shared stack's assets/component; by default it is
    looked up from the component's plugin, and recording is refused when it cannot be found."""
    root = Path(root)
    values = keel_scaffold.load_values(root)
    comps, known = components(root), stacks(root)
    _check_shared(root, comps, known, shared_folder)
    plugin_id = comps[shared_folder]
    assets = Path(assets) if assets else keel_scaffold.stack_assets(keel_scaffold.CORE_ROOT, plugin_id)
    mine = _with_plugin_facts(known[shared_folder], assets)
    for client in clients:
        _check_folder(root, comps, client)
        client_facts = known.get(client, {})
        skill = client_skill(mine, client_facts)
        if skill is None:
            raise keel_scaffold.ScaffoldError(f"`{client}` cannot be a client of `{shared_folder}`")
        if not _gate_open(root, known, shared(root), shared_folder, client, tuple(clients)):
            raise keel_scaffold.ScaffoldError(f"`{client}` cannot sign in via `{shared_folder}` yet: "
                                              f"{gate_message(shared_folder, client)} (record what `{client}` "
                                              f"calls, then wire that server to `{shared_folder}`)")
        if (skill == "(receiver)" and client_facts.get("kind") == "postgres"
                and keel_scaffold.receiver_facts(client_facts) is None):
            raise keel_scaffold.ScaffoldError(keel_scaffold.receiver_gap_message(client))
    if assets is None:
        raise keel_scaffold.ScaffoldError(f"cannot find the assets of {plugin_id}: is the plugin installed and reloaded?")
    recorded = shared(root)
    current = recorded.setdefault(shared_folder, [])
    if not clients and current:
        raise keel_scaffold.ScaffoldError(f"`{shared_folder}` already has clients: {', '.join(current)}")
    added = [folder for folder in comps if folder in clients and folder not in current]
    current.extend(added)
    values["shared"] = recorded
    keel_scaffold.shared_values(root, values, shared_folder, assets)  # a client that cannot render refuses the record
    (root / keel_scaffold.PROJECT_FILE).write_text(json.dumps(values, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    skeleton = assets / "skeleton"
    sources = [source for source in keel_scaffold.component_sources(root, shared_folder, assets)
               if skeleton in source.template_file.parents]
    return added, keel_scaffold.upgrade(root, sources)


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
    target.add_argument("--all", action="store_true", help="a shared component: record its non-shared candidates")
    for each in (found, record):
        each.add_argument("--root", help="project root (default: the Keel project containing the current folder)")


def _run(args: argparse.Namespace) -> int:
    root = keel_scaffold.resolve_root(args.root)
    if args.wiring_action == "candidates":
        for partner, skill in candidates(root, args.folder):
            print(f"{partner} {skill}")
        for partner in gated_out(root, args.folder):
            print(gate_message(partner, args.folder))
        return 0
    known = stacks(root)
    if args.all or is_shared(known.get(args.folder, {})) or is_shared(known.get(args.partner, {})):
        return _run_shared(root, args, known)
    record_wiring(root, args.folder, None if args.none else args.partner)
    if args.none:
        print(f"RECORDED {args.folder}: just the component")
    elif is_app(known.get(args.folder, {})) or is_app(known.get(args.partner, {})):
        app, server = (args.folder, args.partner) if is_app(known.get(args.folder, {})) else (args.partner, args.folder)
        print(f"CALLS {app} \u2192 {server}")
    else:
        first_is_server = _is_server(stacks(root).get(args.folder, {}))
        database, server = (args.partner, args.folder) if first_is_server else (args.folder, args.partner)
        print(f"WIRED {database} \u2192 {server}")
    return 0


def _run_shared(root: Path, args: argparse.Namespace, known: Dict[str, dict]) -> int:
    folder, clients = args.folder, []
    if args.all:
        _check_shared(root, components(root), known, folder)
        recorded = shared(root)
        # Only own clients: a shared client (kafka under obs) is recorded only by an explicit `--to` record, so the
        # add-component skill can ask about it separately and "Not now" records nothing.
        clients = [partner for partner, _ in _client_candidates(root, folder, _known(root), recorded)
                   if not is_shared(known.get(partner, {}))]
        if not clients and recorded.get(folder):
            print(f"no new clients for `{folder}`")
            return 0
    elif args.partner:
        # Two shared folders neither of which receives the other: the `--to` folder is taken as owner, and refused.
        folder, client = owner_of(_known(root), folder, args.partner) or (args.partner, folder)
        clients = [client]
    added, report = record_shared(root, folder, clients)
    for client in added:
        print(f"CLIENT {client} \u2192 {folder}")
    if args.all and not clients:
        print(f"RECORDED {folder}: just the component (no components to wire)")
    elif args.partner and not added:
        print(f"`{clients[0]}` is already a client of `{folder}`")
    elif not clients:
        print(f"RECORDED {folder}: just the component")
    for line in report:
        print(line)
    return 0


keel_scaffold.extra_command("wiring", _register, _run)
