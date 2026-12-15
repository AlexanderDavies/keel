"""Scaffolding for Keel projects: render templates, manage Keel-owned marker blocks, create projects and components.

Keel-owned content sits between `<!-- keel:begin <id> -->` / `<!-- keel:end <id> -->` (Markdown) or
`# keel:begin <id>` / `# keel:end <id>` (shell/YAML). Everything outside those markers belongs to the project.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

PLACEHOLDER = re.compile(r"\{\{([A-Za-z_]+)\}\}")
BEGIN = re.compile(r"^\s*(?:<!--|#)\s*keel:begin\s+([\w-]+)\s*(?:-->)?\s*$")
END = re.compile(r"^\s*(?:<!--|#)\s*keel:end\s+([\w-]+)\s*(?:-->)?\s*$")
# Blocks that collect entries as components are added: owned by add_component, never refreshed by upgrade.
ACCUMULATOR_BLOCKS = {"components", "component-map"}
PROJECT_FILE = Path(".keel") / "project.json"
CORE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ASSETS = CORE_ROOT / "assets"
DEFAULT_KEEL_REPO = "AlexanderDavies/keel"
DEFAULT_KEEL_REF = "stable"
KEEL_REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9._-]+$")
KEEL_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
BUNDLE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9-]*(\.[A-Za-z][A-Za-z0-9-]*)+$")
INPUT_NAME_RE = re.compile(r"^[A-Za-z_]+$")  # what a {{placeholder}} can name


class Source(NamedTuple):
    """A project file Keel keeps blocks in, its template, and the values to render it with beyond the project's."""
    project_file: Path
    template_file: Path
    routing: str
    values: Optional[Dict[str, str]] = None


class ScaffoldError(Exception):
    pass


class StoredValueError(ScaffoldError):
    """A value in .keel/project.json is unsafe to render into project files."""


# --------------------------------------------------------------------------- text


def render(text: str, values: Dict[str, str]) -> str:
    def substitute(match: "re.Match[str]") -> str:
        key = match.group(1)
        if key not in values:
            raise ScaffoldError(f"unknown placeholder {{{{{key}}}}}")
        return values[key]

    return PLACEHOLDER.sub(substitute, text)


def _spans(text: str) -> Dict[str, Tuple[int, int]]:
    """Character offsets (start, end) of each block's content, i.e. the lines between its markers."""
    spans, open_blocks, offset = {}, {}, 0
    for line in text.splitlines(keepends=True):
        begin, end = BEGIN.match(line.rstrip("\n")), END.match(line.rstrip("\n"))
        if begin:
            open_blocks[begin.group(1)] = offset + len(line)
        elif end and end.group(1) in open_blocks:
            spans[end.group(1)] = (open_blocks.pop(end.group(1)), offset)
        offset += len(line)
    return spans


def blocks(text: str) -> Dict[str, str]:
    return {block_id: text[start:end] for block_id, (start, end) in _spans(text).items()}


def _replace(text: str, replacements: Dict[str, str]) -> str:
    spans = _spans(text)
    for block_id, (start, end) in sorted(spans.items(), key=lambda item: item[1][0], reverse=True):
        if block_id in replacements:
            text = text[:start] + replacements[block_id] + text[end:]
    return text


def _rendered_template_blocks(template_text: str, routing: str,
                              values: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    return {block_id: render(content, dict(values or {}, routing=routing))
            for block_id, content in blocks(template_text).items() if block_id not in ACCUMULATOR_BLOCKS}


def refresh_blocks(project_text: str, template_text: str, routing: str = "",
                   values: Optional[Dict[str, str]] = None) -> Tuple[str, List[str]]:
    wanted = _rendered_template_blocks(template_text, routing, values)
    present = _spans(project_text)
    missing = [block_id for block_id in wanted if block_id not in present]
    return _replace(project_text, {k: v for k, v in wanted.items() if k in present}), missing


def stale_blocks(project_text: str, template_text: str, routing: str,
                 values: Optional[Dict[str, str]] = None) -> List[str]:
    current = blocks(project_text)
    return [block_id for block_id, content in _rendered_template_blocks(template_text, routing, values).items()
            if block_id in current and current[block_id] != content]


def insert_into_block(text: str, block_id: str, addition: str) -> str:
    spans = _spans(text)
    if block_id not in spans:
        raise ScaffoldError(f"no keel block '{block_id}'")
    start, end = spans[block_id]
    content = text[start:end]
    if not addition.endswith("\n"):
        addition += "\n"
    if addition in content:
        return text
    return text[:end] + addition + text[end:]


def _marker_spans(text: str) -> Dict[str, Tuple[int, int]]:
    """Character offsets (start, end) of each block including its begin and end marker lines."""
    spans, open_blocks, offset = {}, {}, 0
    for line in text.splitlines(keepends=True):
        begin, end = BEGIN.match(line.rstrip("\n")), END.match(line.rstrip("\n"))
        if begin:
            open_blocks[begin.group(1)] = offset
        elif end and end.group(1) in open_blocks:
            spans[end.group(1)] = (open_blocks.pop(end.group(1)), offset + len(line))
        offset += len(line)
    return spans


def add_missing_blocks(project_text: str, template_text: str, routing: str, ids: List[str],
                       values: Optional[Dict[str, str]] = None) -> str:
    """Insert the template blocks `ids` (marker lines included) after the preceding template block, else at the end."""
    template_spans = _marker_spans(template_text)
    order = sorted(template_spans, key=lambda block_id: template_spans[block_id][0])
    for block_id in [i for i in order if i in ids]:
        start, end = template_spans[block_id]
        block = render(template_text[start:end], dict(values or {}, routing=routing))
        if not block.endswith("\n"):
            block += "\n"
        present = _marker_spans(project_text)
        previous = [i for i in order[:order.index(block_id)] if i in present]
        if previous:
            at = present[previous[-1]][1]
            if not project_text[:at].endswith("\n"):
                project_text = project_text[:at] + "\n" + project_text[at:]
                at += 1
            project_text = project_text[:at] + "\n" + block + project_text[at:]
        else:
            if project_text and not project_text.endswith("\n"):
                project_text += "\n"
            project_text += ("\n" if project_text else "") + block
    return project_text


def _anchor(content: str) -> Optional[str]:
    """The first non-blank, non-comment line of a rendered block (else its first non-blank line)."""
    lines = [l.rstrip() for l in content.splitlines() if l.strip()]
    code = [l for l in lines if not l.lstrip().startswith("#")]
    return (code or lines or [None])[0]


def has_unmarked_content(project_text: str, template_text: str, routing: str, block_id: str,
                         values: Optional[Dict[str, str]] = None) -> bool:
    """True if the project already holds this template block's content outside every keel block."""
    content = _rendered_template_blocks(template_text, routing, values).get(block_id, "")
    anchor = _anchor(content)
    if anchor is None:
        return False
    outside, last = [], 0
    for start, end in sorted(_marker_spans(project_text).values()):
        outside.append(project_text[last:start])
        last = end
    outside.append(project_text[last:])
    return anchor in (l.rstrip() for l in "".join(outside).splitlines())


def merge_settings(existing: dict, keel_part: dict) -> dict:
    merged = dict(existing)
    for key, value in keel_part.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge_settings(merged[key], value)
        else:
            merged[key] = value
    return merged


# --------------------------------------------------------------------------- files


def _plan_tree(src: Path, dest: Path, values: Dict[str, str]) -> List[Tuple[Path, Path, Optional[str]]]:
    """(source, target, rendered text or None for binary files) for every file under src."""
    planned = []
    for path in sorted(p for p in src.rglob("*") if p.is_file()):
        target = dest / render(path.relative_to(src).as_posix(), values)
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            planned.append((path, target, None))
            continue
        planned.append((path, target, render(text, values)))
    return planned


def _write_planned(planned: List[Tuple[Path, Path, Optional[str]]]) -> List[Path]:
    for source, target, text in planned:
        target.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            shutil.copyfile(source, target)
        else:
            target.write_text(text, encoding="utf-8")
        shutil.copymode(source, target)
    return [target for _, target, _ in planned]


def _routing(assets: Path) -> str:
    path = assets / "routing.md"
    return path.read_text(encoding="utf-8").rstrip("\n") if path.exists() else ""


def resolve_keel_repo(flag: Optional[str]) -> str:
    """--keel-repo, then the KEEL_REPO environment variable, then the public default."""
    return flag or os.environ.get("KEEL_REPO") or DEFAULT_KEEL_REPO


def validate_keel_repo(repo: str) -> None:
    if not isinstance(repo, str) or not KEEL_REPO_RE.fullmatch(repo):
        raise ScaffoldError(f"invalid keel repo {repo!r}: use owner/name, e.g. AlexanderDavies/keel")


def validate_keel_ref(ref: str) -> None:
    if not isinstance(ref, str) or not KEEL_REF_RE.fullmatch(ref) or ".." in ref or ref.endswith("/"):
        raise ScaffoldError(f"invalid keel ref {ref!r}: a branch, tag or 40-character commit SHA "
                            "(letters, digits, '.', '_', '-', '/'; no spaces or shell characters)")


def load_values(root: Path) -> Dict[str, str]:
    path = Path(root) / PROJECT_FILE
    if not path.exists():
        raise ScaffoldError(f"{PROJECT_FILE} not found — is this a Keel project? (run keel new-project)")
    try:
        values = json.loads(path.read_bytes().decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as error:
        raise ScaffoldError(f"{PROJECT_FILE} is not valid JSON ({error}); fix it (a merge conflict?)") from None
    if not isinstance(values, dict):
        raise ScaffoldError(f"{PROJECT_FILE} must be a JSON object")
    values.setdefault("keel_repo", DEFAULT_KEEL_REPO)
    values.setdefault("keel_ref", DEFAULT_KEEL_REF)  # projects created before keel_ref existed
    try:  # these are rendered into the CI workflow's shell, so refuse anything but plain names
        validate_keel_repo(values["keel_repo"])
        validate_keel_ref(values["keel_ref"])
    except ScaffoldError as error:
        raise StoredValueError(f"{PROJECT_FILE}: {error}") from None
    return values


WORKFLOW_MARKER = "keel:begin workflow"


def find_root(start: Path) -> Optional[Path]:
    """The nearest folder at or above `start` that is a Keel project."""
    start = Path(start).resolve()
    for folder in [start, *start.parents]:
        if (folder / PROJECT_FILE).exists():
            return folder
        claude = folder / "CLAUDE.md"
        try:
            if claude.is_file() and WORKFLOW_MARKER in claude.read_bytes().decode("utf-8", errors="replace"):
                return folder
        except OSError:
            continue
    return None


def branch_slug(branch: str) -> str:
    """A filename-safe, collision-free form of a branch name.

    Readable form: `/` becomes `--`, any other character outside [A-Za-z0-9._-] becomes `-`. When that is lossy
    (the name contains `--`, or a character outside [A-Za-z0-9._/-]) or would equal `detached` (the detached-HEAD
    file), `-` plus the first 8 hex chars of sha1(branch, UTF-8) is appended, so distinct branches never share
    a slug. Simple names like `feature/x` stay reversible (`feature--x`)."""
    readable = "".join(ch if (ch.isascii() and (ch.isalnum() or ch in "._-")) else ("--" if ch == "/" else "-")
                       for ch in branch).lstrip(".") or "branch"
    lossy = "--" in branch or any(not (ch.isascii() and (ch.isalnum() or ch in "._/-")) for ch in branch)
    if lossy or readable == "detached" or readable != branch.replace("/", "--"):
        readable += "-" + hashlib.sha1(branch.encode("utf-8", errors="surrogateescape")).hexdigest()[:8]
    return readable


def current_branch(root: Path) -> Optional[str]:
    """The checked-out branch, or None on a detached HEAD, outside git, or when git is unavailable.

    Works in a repository with no commits (unborn branch)."""
    try:
        result = subprocess.run(["git", "symbolic-ref", "--short", "-q", "HEAD"], cwd=str(root),
                                capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    name = result.stdout.decode("utf-8", errors="replace").strip()
    return name if result.returncode == 0 and name else None


def git(root: Path, *args: str) -> Optional[str]:
    """stdout of `git <args>` run in root, or None on failure, timeout or missing git."""
    try:
        result = subprocess.run(["git", *args], cwd=str(root), capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.decode("utf-8", errors="replace")


def worktrees(root: Path) -> List[Tuple[Path, Optional[str]]]:
    """(path, branch) for every worktree of the repository containing root; branch is None when detached."""
    try:
        result = subprocess.run(["git", "worktree", "list", "--porcelain"], cwd=str(root), capture_output=True,
                                timeout=10)
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    found: List[Tuple[Path, Optional[str]]] = []
    for entry in result.stdout.decode("utf-8", errors="replace").split("\n\n"):
        path, branch = None, None
        for line in entry.splitlines():
            if line.startswith("worktree "):
                path = Path(line[len("worktree "):])
            elif line.startswith("branch refs/heads/"):
                branch = line[len("branch refs/heads/"):]
        if path is not None:
            found.append((path, branch))
    return found


def resolve_root(given: Optional[str]) -> Path:
    """An explicit --root, or the Keel project containing the current directory."""
    if given:
        return Path(given)
    root = find_root(Path.cwd())
    if root is None:
        raise ScaffoldError("not inside a Keel project (no .keel/project.json above the current folder); "
                            "pass --root or cd into the project")
    return root


APP_NAME = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
PKG_SEGMENT = re.compile(r"^[a-z_][a-z0-9_]*$")
JAVA_RESERVED = frozenset("""abstract assert boolean break byte case catch char class const continue default do double
else enum extends final finally float for goto if implements import instanceof int interface long native new package
private protected public return short static strictfp super switch synchronized this throw throws transient try void
volatile while true false null _""".split())


def validate_app_name(name: str) -> None:
    if not isinstance(name, str) or not APP_NAME.fullmatch(name):
        raise ScaffoldError(f"invalid app name {name!r}: use lowercase kebab-case starting with a letter, e.g. orders")


def validate_base_pkg(pkg: str) -> None:
    segments = pkg.split(".") if isinstance(pkg, str) else []
    for segment in segments:
        if not PKG_SEGMENT.fullmatch(segment) or segment in JAVA_RESERVED:
            raise ScaffoldError(f"invalid base package {pkg!r}: each dot-separated segment must be lowercase "
                                "letters, digits or underscores, not start with a digit, and not be a Java keyword")
    if not segments:
        raise ScaffoldError("invalid base package '': e.g. com.example.orders")


def validate_bundle_id(bundle_id: str) -> None:
    if not isinstance(bundle_id, str) or not BUNDLE_ID_RE.fullmatch(bundle_id):
        raise ScaffoldError(f"invalid bundle id {bundle_id!r}: use a reverse-DNS identifier, two or more "
                            "dot-separated parts of letters, digits and hyphens, each starting with a letter, "
                            "e.g. com.example.orders.app")


# Component inputs (`keel add-component --value NAME=VALUE`) that have a rule of their own.
INPUT_VALIDATORS = {"bundle_id": validate_bundle_id}


def parse_inputs(pairs: List[str], project: dict) -> Dict[str, str]:
    """`NAME=VALUE` strings as values; a name must be a placeholder name the project does not already define."""
    inputs: Dict[str, str] = {}
    for pair in pairs:
        name, sep, value = pair.partition("=")
        if not sep or not INPUT_NAME_RE.fullmatch(name):
            raise ScaffoldError(f"invalid --value {pair!r}: use NAME=VALUE, NAME being letters and underscores")
        if name in project or name in COMPUTED_VALUES or name.startswith("port_"):
            raise ScaffoldError(f"invalid --value {pair!r}: {name} is already a project value")
        inputs[name] = value
    return inputs


def parse_ports(pairs: List[str]) -> Dict[str, int]:
    ports = {}
    for pair in pairs:
        name, sep, port = pair.partition("=")
        if not sep or not INPUT_NAME_RE.fullmatch(name) or not port.isdigit() or not 0 < int(port) < 65536:
            raise ScaffoldError(f"bad --port {pair!r}: use NAME=PORT, e.g. http=8080")
        ports[name] = int(port)
    return ports


def stack_facts(assets: Path) -> dict:
    path = Path(assets) / "stack.json"
    try:
        facts = json.loads(path.read_text(encoding="utf-8"))
        component = facts["component"]
    except (OSError, ValueError, KeyError, TypeError):
        raise ScaffoldError(f"{path} is missing or has no \"component\" name") from None
    if not isinstance(component, str) or not component:
        raise ScaffoldError(f"{path} must name the component as a string")
    return facts


def stack_component(assets: Path) -> str:
    return stack_facts(assets)["component"]


def allocate_ports(project: dict, wanted: Dict[str, int]) -> Dict[str, int]:
    ports = project.get("ports")
    taken = {n for p in (ports.values() if isinstance(ports, dict) else []) if isinstance(p, dict)
             for n in p.values() if isinstance(n, int)}
    allocated: Dict[str, int] = {}
    for name, port in wanted.items():
        while port in taken:
            port += 1
        taken.add(port)
        allocated[name] = port
    return allocated


COMPUTED_VALUES = frozenset({"component", "base_pkg_path", "app_name_sql", "routing"})


def component_values(project: dict, component: str) -> Dict[str, str]:
    """The project's string values plus the component's own: its folder, derived names, ports, and the string facts
    recorded under `stacks.<component>` (so an input such as `bundle_id` renders again from its record)."""
    values = {k: v for k, v in project.items() if isinstance(v, str)}
    app_name = values.get("app_name", "")
    values.update(component=component, base_pkg_path=values.get("base_pkg", "").replace(".", "/"),
                  app_name_sql=app_name.replace("-", "_"))
    stacks = project.get("stacks")
    record = stacks.get(component) if isinstance(stacks, dict) else None
    for key, value in (record.items() if isinstance(record, dict) else []):
        if isinstance(value, str) and key not in values:
            values[key] = value
    ports = project.get("ports")
    own = ports.get(component) if isinstance(ports, dict) else None
    for name, port in (own.items() if isinstance(own, dict) else []):
        values[f"port_{name}"] = str(port)
    return values


def receiver_facts(facts: dict) -> Optional[Tuple[str, str]]:
    """(database, monitor role) a client's receiver connects with, or None when its record lacks either."""
    roles = facts.get("roles") if isinstance(facts.get("roles"), dict) else {}
    database, monitor = facts.get("database"), roles.get("monitor")
    if isinstance(database, str) and database and isinstance(monitor, str) and monitor:
        return database, monitor
    return None


def receiver_gap_message(client: str) -> str:
    return (f"`{client}` has no monitor role recorded (`database` or `roles.monitor` is missing from "
            f"`stacks.{client}` in {PROJECT_FILE.as_posix()}): run `keel upgrade`, which fills in `roles.monitor`, or "
            f"add `database` and `roles.monitor` to `stacks.{client}` by hand. The role itself exists in the "
            f"database only once `{client}/initdb/` creates it and the development volume is recreated")


def _render_client_template(assets: Path, template: str, values: Dict[str, str], what: str) -> List[str]:
    try:
        text = render((Path(assets) / template).read_text(encoding="utf-8"), values)
    except OSError as error:
        raise ScaffoldError(f"cannot read the {what} template {template} ({error})") from None
    return [line.rstrip() for line in text.splitlines()]


def shared_values(root: Path, project: dict, component: str, assets: Path) -> Dict[str, str]:
    """A shared component's generated values, from its recorded clients that exist and have a template.

    `shared_receivers`: each client's receiver template rendered with its values, indented under `receivers:`;
    `shared_pipeline`: a `metrics/infra` pipeline reading those receivers, or "" when there are none;
    `shared_alerts`: `groups:` then each client's alert template rendered and indented, or `groups: []` with none.
    A `postgres` client also needs its monitor role recorded; without it its receiver is a `# skipped:` comment."""
    facts = stack_facts(assets)
    templates = facts.get("receivers") if isinstance(facts.get("receivers"), dict) else {}
    alert_templates = facts.get("client_alerts") if isinstance(facts.get("client_alerts"), dict) else {}
    recorded, stacks = project.get("shared"), project.get("stacks")
    clients = recorded.get(component) if isinstance(recorded, dict) else None
    stacks = stacks if isinstance(stacks, dict) else {}
    lines: List[str] = []
    ids: List[str] = []
    alerts: List[str] = []
    for client in clients if isinstance(clients, list) else []:
        client_facts = stacks.get(client) if isinstance(client, str) else None
        if (not isinstance(client_facts, dict) or isinstance(client_facts.get("wires"), dict)
                or not (Path(root) / client).is_dir()):
            continue
        kind = client_facts.get("kind")
        values = component_values(project, client)
        template = templates.get(kind)
        connect = receiver_facts(client_facts) if kind == "postgres" else None
        if isinstance(template, str) and kind == "postgres" and connect is None:
            lines.append(f"  # skipped: {receiver_gap_message(client)}")
        elif isinstance(template, str):
            if connect is not None:
                values.update(client_database=connect[0], client_monitor_role=connect[1])
            rendered = _render_client_template(assets, template, values, "receiver")
            ids += [line[:-1] for line in rendered if line.endswith(":") and not line[:1].isspace()]
            lines += [f"  {line}" if line else "" for line in rendered]
        alert = alert_templates.get(kind)
        if isinstance(alert, str):
            alerts += [f"  {line}" if line else "" for line in _render_client_template(assets, alert, values, "alert")]
    pipeline = ""
    if ids:
        pipeline = "\n".join(["    metrics/infra:", "      receivers:"] + [f"        - {i}" for i in ids]
                             + ["      processors: [memory_limiter, batch]", "      exporters: [otlp_http]"])
    return {"shared_receivers": "\n".join(lines), "shared_pipeline": pipeline,
            "shared_alerts": "\n".join(["groups:"] + alerts) if alerts else "groups: []"}


def _stack_record(facts: dict, values: Dict[str, str]) -> dict:
    """What project.json's `stacks` keeps for a component: its stack.json facts, rendered, minus what lives elsewhere."""
    return _render_deep({k: v for k, v in facts.items() if k not in NOT_RECORDED}, values)


# stack.json keys that are not facts about the project: `ports` live in project.json `ports`, `project_files` are
# assets to copy, `project_file_endpoints` names the endpoint a project file specifies, and `reserved_values` lists
# values a stack cannot build with.
NOT_RECORDED = ("component", "source_dir", "ports", "project_files", "project_file_endpoints", "reserved_values",
                "adopt_hints")


def _inside(base: Path, rel: object, what: str) -> Path:
    """base / rel, refused unless rel is a relative path that stays under base."""
    if not isinstance(rel, str) or not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise ScaffoldError(f"stack.json `project_files`: {what} {rel!r} must be a relative path inside it")
    return base / rel


def _specified_elsewhere(target: Path, endpoint: object) -> Optional[Path]:
    """Another contract beside `target` (any `*.md` but the folder's README index) that names `endpoint` in code."""
    if not isinstance(endpoint, str) or not endpoint or not target.parent.is_dir():
        return None
    needle = f"`{endpoint}`"
    for other in sorted(target.parent.glob("*.md")):
        if other == target or other.name.lower() == "readme.md" or not other.is_file():
            continue
        if needle in other.read_text(encoding="utf-8", errors="ignore"):
            return other
    return None


def _plan_project_files(root: Path, assets: Path, facts: dict, values: Dict[str, str],
                        kept: Optional[List[str]] = None) -> List[Tuple[Path, Path, Optional[str]]]:
    """The stack's `project_files` ({project-rel path: assets-rel path}) whose target is missing, rendered. A target
    that `project_file_endpoints` says specifies an endpoint is skipped when another contract in its folder already
    does; `kept` gains a line saying so."""
    wanted = facts.get("project_files")
    if wanted is None:
        return []
    if not isinstance(wanted, dict):
        raise ScaffoldError("stack.json `project_files` must map project paths to asset paths")
    endpoints = facts.get("project_file_endpoints") or {}
    if not isinstance(endpoints, dict):
        raise ScaffoldError("stack.json `project_file_endpoints` must map project paths to endpoints")
    planned = []
    for target_rel, source_rel in sorted(wanted.items()):
        target = _inside(root, render(target_rel, values) if isinstance(target_rel, str) else target_rel,
                         "project path")
        source = _inside(assets, source_rel, "asset path")
        if not source.is_file():
            raise ScaffoldError(f"stack.json `project_files`: asset {source_rel} not found")
        if target.exists():
            continue
        endpoint = endpoints.get(target_rel)
        theirs = _specified_elsewhere(target, endpoint)
        if theirs is not None:
            if kept is not None:
                kept.append(f"KEPT {theirs.relative_to(root).as_posix()}: it specifies `{endpoint}`, so "
                            f"{target.relative_to(root).as_posix()} was not written")
            continue
        try:
            text = source.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            planned.append((source, target, None))
            continue
        planned.append((source, target, render(text, values)))
    return planned


def _render_deep(value, values: Dict[str, str]):
    if isinstance(value, str):
        return render(value, values)
    if isinstance(value, dict):
        return {k: _render_deep(v, values) for k, v in value.items()}
    if isinstance(value, list):
        return [_render_deep(v, values) for v in value]
    return value


# `specs` is the core CI job id in keel.yml; a component of that name would duplicate it.
RESERVED_FOLDERS = frozenset({"docs", "scripts", "specs", ".keel", ".claude", ".github"})


def validate_component_name(root: Path, name: str) -> None:
    if not isinstance(name, str) or not APP_NAME.fullmatch(name):
        raise ScaffoldError(f"invalid component folder name {name!r}: use lowercase kebab-case starting with a "
                            "letter, e.g. api")
    if name in RESERVED_FOLDERS:
        raise ScaffoldError(f"{name!r} is reserved for Keel; choose another folder name")
    if (Path(root) / name).exists():
        raise ScaffoldError(f"{name} already exists in the project; choose another folder name")


def stack_assets(plugin_root: Path, plugin_id: str) -> Optional[Path]:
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


def installed_stacks(plugin_root: Path) -> Dict[str, Path]:
    """plugin name -> assets/component for every stack plugin found next to keel-core (repo or plugin cache)."""
    plugin_root = Path(plugin_root).resolve()
    names = set()
    for parent in (plugin_root.parent, plugin_root.parent.parent):
        if parent.is_dir():
            names.update(p.name for p in parent.iterdir() if p.is_dir() and p.name.startswith("keel-"))
    found = {}
    for name in sorted(names - {"keel-core"}):
        assets = stack_assets(plugin_root, name)
        if assets is not None and (assets / "stack.json").is_file():
            found[name] = assets
    return found


def _hint_matches(folder: Path, hint: object) -> bool:
    if not isinstance(hint, dict) or not isinstance(hint.get("file"), str):
        return False
    pattern = hint.get("pattern")
    for path in folder.glob(hint["file"]):
        if not isinstance(pattern, str):
            return True
        try:
            if path.is_file() and re.search(pattern, path.read_text(encoding="utf-8", errors="ignore"), re.M):
                return True
        except OSError:
            continue
    return False


def adopt_suggestions(root: Path, stacks: Dict[str, Path]) -> List[Tuple[str, str]]:
    """(folder, plugin id) for each top-level folder whose files match a stack's `adopt_hints`. Folders that are
    reserved, hidden or already components are skipped; a folder can match more than one stack."""
    root = Path(root)
    project = load_values(root) if (root / PROJECT_FILE).exists() else {}
    components = project.get("components") if isinstance(project.get("components"), dict) else {}
    suggestions = []
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        if folder.name.startswith(".") or folder.name in RESERVED_FOLDERS or folder.name in components:
            continue
        for name, assets in sorted(stacks.items()):
            try:
                hints = stack_facts(assets).get("adopt_hints") or []
            except ScaffoldError:
                continue
            if any(_hint_matches(folder, hint) for hint in hints):
                suggestions.append((folder.name, f"{name}@keel"))
    return suggestions


def suggest_component_name(root: Path, default: str) -> str:
    candidate, number = default, 1
    while (Path(root) / candidate).exists():
        number += 1
        candidate = f"{default}-{number}"
    return candidate


BLOCKS_FILE = Path(".keel") / "blocks.json"


def read_delivered(root: Path) -> Optional[Dict[str, List[str]]]:
    """The blocks Keel has delivered per file, or None for a project that predates `.keel/blocks.json`."""
    try:
        data = json.loads((Path(root) / BLOCKS_FILE).read_bytes().decode("utf-8"))
        delivered = data["delivered"]
        return {str(k): [str(i) for i in v] for k, v in delivered.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _record_delivered(root: Path, additions: Dict[str, List[str]]) -> None:
    delivered = read_delivered(root) or {}
    for rel, ids in additions.items():
        merged = delivered.get(rel, [])
        delivered[rel] = merged + [i for i in ids if i not in merged]
    path = Path(root) / BLOCKS_FILE
    text = json.dumps({"delivered": {k: delivered[k] for k in sorted(delivered)}}, indent=2) + "\n"
    try:
        if path.read_text(encoding="utf-8") == text:
            return
    except (OSError, UnicodeDecodeError):
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _blocks_of(root: Path, files: List[Path]) -> Dict[str, List[str]]:
    found = {}
    for file in files:
        try:
            ids = list(blocks(file.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError):
            continue
        if ids:
            found[file.relative_to(root).as_posix()] = ids
    return found


def new_project(root: Path, values: Dict[str, str], assets: Path) -> List[Path]:
    root, assets = Path(root), Path(assets)
    validate_app_name(values.get("app_name", ""))
    validate_base_pkg(values.get("base_pkg", ""))
    validate_keel_repo(values.get("keel_repo", DEFAULT_KEEL_REPO))
    values = dict(values, keel_ref=values.get("keel_ref", DEFAULT_KEEL_REF))
    validate_keel_ref(values["keel_ref"])
    branch = (git(root, "symbolic-ref", "--quiet", "--short", "HEAD") or "").strip() if root.is_dir() else ""
    if branch and "default_branch" not in values:
        values["default_branch"] = branch  # keel gate's fallback when the default is neither main nor master
    rendered_values = dict(values, routing=_routing(assets))
    planned = _plan_tree(assets / "project", root, rendered_values)
    project_file = root / PROJECT_FILE
    clashes = [t for _, t, _ in planned if t.exists()] + ([project_file] if project_file.exists() else [])
    if clashes:
        names = ", ".join(sorted(str(p.relative_to(root)) for p in clashes))
        raise ScaffoldError(f"refusing to overwrite existing files: {names}")
    written = _write_planned(planned)
    project_file.parent.mkdir(parents=True, exist_ok=True)
    project_file.write_text(json.dumps(values, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _record_delivered(root, _blocks_of(root, written))
    return written + [project_file]


# Line-set files: the project's lines plus Keel's missing ones, in both modes (overwriting one would un-ignore files).
UNION_FILES = frozenset({".gitignore"})
# Files whose Keel blocks can be appended after the project's own text without changing what the file does.
APPENDABLE_SUFFIXES = (".md", ".gitattributes")


def _appendable(target: Path) -> bool:
    return target.name.endswith(APPENDABLE_SUFFIXES)


def _same_content(target: Path, source: Path, text: Optional[str]) -> bool:
    try:
        return target.read_bytes() == (source.read_bytes() if text is None else text.encode("utf-8"))
    except OSError:
        return False


def _adopt_plan(root: Path, planned: List[Tuple[Path, Path, Optional[str]]], routing: str,
                values: Dict[str, str], replace: List[str], overwrite: bool, merge_md: bool = True
                ) -> Tuple[List[Tuple[Path, Path, Optional[str]]], Dict[Path, str], List[str], List[str]]:
    """Classify each planned (source, target, text) for adoption. Returns (files to write whole, merged texts,
    report lines, conflict lines). Never touches the disk."""
    unknown = sorted(set(replace) - {t.relative_to(root).as_posix() for _, t, _ in planned})
    if unknown:
        raise ScaffoldError("--replace names files Keel does not write: " + ", ".join(unknown))
    whole: List[Tuple[Path, Path, Optional[str]]] = []
    merged: Dict[Path, str] = {}
    report: List[str] = []
    conflicts: List[str] = []
    for source, target, text in planned:
        rel = target.relative_to(root).as_posix()
        if rel == SETTINGS_REL and target.exists():
            settings = merge_settings(_read_settings(target), json.loads(text or "{}"))
            merged[target] = json.dumps(settings, indent=2) + "\n"
            report.append(f"MERGED {rel} (settings)")
            continue
        if not target.exists():
            whole.append((source, target, text))
            report.append(f"WROTE {rel}")
            continue
        if target.name in UNION_FILES and text is not None:
            current = target.read_text(encoding="utf-8")
            have = {line.strip() for line in current.splitlines()}
            added = [line for line in text.splitlines() if line.strip() and line.strip() not in have]
            if added:
                merged[target] = current + ("" if current.endswith("\n") or not current else "\n") + \
                    "\n".join(added) + "\n"
                report.append(f"MERGED {rel} (+{len(added)} lines)")
            continue
        if _same_content(target, source, text):
            continue
        if overwrite or rel in replace:
            whole.append((source, target, text))
            report.append(f"REPLACED {rel}")
            continue
        template = source.read_text(encoding="utf-8") if text is not None else ""
        wanted = list(blocks(template))
        if not wanted:
            report.append(f"KEPT {rel}")
            continue
        try:
            current = target.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            current = ""
        missing = [i for i in wanted if i not in blocks(current)]
        if not missing:
            report.append(f"KEPT {rel} (has Keel's blocks)")
        elif merge_md and _appendable(target):
            merged[target] = add_missing_blocks(current, template, routing, missing, values)
            report.append(f"MERGED {rel} (+{', '.join(missing)})")
        else:
            conflicts.append(f"CONFLICT {rel}: exists without Keel's blocks ({', '.join(missing)}); pass "
                             f"--replace {rel} to take Keel's version (yours stays in git history), --overwrite for "
                             "every file, or add the blocks by hand")
    return whole, merged, report, conflicts


def _existing_default_branch(root: Path) -> str:
    """An existing repository's default branch: origin/HEAD, else a local main or master, else the current branch.
    Not simply HEAD: adoption runs on its own feature branch."""
    if not root.is_dir():
        return ""
    remote = (git(root, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD") or "").strip()
    if remote.startswith("origin/"):
        return remote[len("origin/"):]
    for name in ("main", "master"):
        if (git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}") or "").strip():
            return name
    return (git(root, "symbolic-ref", "--quiet", "--short", "HEAD") or "").strip()


def adopt_project(root: Path, values: Dict[str, str], assets: Path, replace: Optional[List[str]] = None,
                  overwrite: bool = False) -> List[str]:
    """Bring an existing repository under Keel. Merge mode (default) writes missing files, appends Keel's blocks to
    Markdown that lacks them and keeps the rest; a non-Markdown file without its blocks is a CONFLICT and nothing is
    written. `replace` names files to take Keel's version of; `overwrite` does so for every differing file. Settings
    are always merged. Returns the report lines."""
    root, assets = Path(root), Path(assets)
    validate_app_name(values.get("app_name", ""))
    validate_base_pkg(values.get("base_pkg", ""))
    validate_keel_repo(values.get("keel_repo", DEFAULT_KEEL_REPO))
    values = dict(values, keel_ref=values.get("keel_ref", DEFAULT_KEEL_REF))
    validate_keel_ref(values["keel_ref"])
    project_file = root / PROJECT_FILE
    if project_file.exists():
        raise ScaffoldError(f"{PROJECT_FILE} exists: this is already a Keel project; use keel upgrade")
    if "default_branch" not in values:
        branch = _existing_default_branch(root)
        if branch:
            values["default_branch"] = branch
    routing = _routing(assets)
    rendered_values = dict(values, routing=routing)
    planned = _plan_tree(assets / "project", root, rendered_values)
    whole, merged, report, conflicts = _adopt_plan(root, planned, routing, rendered_values, list(replace or []),
                                                   overwrite)
    if conflicts:
        raise ScaffoldError("nothing written:\n" + "\n".join(conflicts))
    written = _write_planned(whole)
    for target, text in merged.items():
        target.write_text(text, encoding="utf-8")
    project_file.parent.mkdir(parents=True, exist_ok=True)
    project_file.write_text(json.dumps(dict(values, adopted=True), indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
    _record_delivered(root, _blocks_of(root, written + [t for t in merged if t.name != "settings.json"]))
    return report


BLOCK_INSERTS = (("dev-entry.sh", "dev.sh", "components"),
                 ("ci-job.yml", ".github/workflows/keel.yml", "components"),
                 ("product-row.md", "docs/specs/product.md", "component-map"))


def _refuse_reserved(facts: dict, values: Dict[str, str]) -> None:
    """Refuse a value the stack lists under `reserved_values` (compared case-insensitively: macOS file names are)."""
    reserved = facts.get("reserved_values") or {}
    if not isinstance(reserved, dict):
        raise ScaffoldError("stack.json `reserved_values` must map placeholder names to lists of values")
    for name, taken in reserved.items():
        value = values.get(name)
        if isinstance(value, str) and value.lower() in {str(t).lower() for t in taken}:
            raise ScaffoldError(
                f"{name} `{value}` (from the project name {values.get('app_name', '')!r}) is a module or type the "
                f"{facts.get('kind', 'component')} component uses: its target would shadow it and the build "
                "would fail. Keel cannot add this stack to a project with that name.")


def _validate_adopted_folder(root: Path, name: str, project: Optional[dict]) -> None:
    if not isinstance(name, str) or not APP_NAME.fullmatch(name):
        raise ScaffoldError(f"invalid component folder name {name!r}: use lowercase kebab-case starting with a "
                            "letter, e.g. api")
    if name in RESERVED_FOLDERS:
        raise ScaffoldError(f"{name!r} is reserved for Keel; it cannot be a component")
    if not (Path(root) / name).is_dir():
        raise ScaffoldError(f"{name} does not exist; --adopt records an existing folder (drop --adopt to scaffold "
                            "a new one)")
    components = (project or {}).get("components")
    if isinstance(components, dict) and name in components:
        raise ScaffoldError(f"{name} is already a component ({components[name]})")


def _given_ports(ports: Dict[str, dict], component: str, allocated: Dict[str, int],
                 given: Dict[str, int]) -> Dict[str, int]:
    unknown = sorted(set(given) - set(allocated))
    if unknown:
        raise ScaffoldError(f"unknown port name(s) {', '.join(unknown)}; this stack's ports are "
                            f"{', '.join(sorted(allocated)) or 'none'}")
    taken = {n: c for c, p in ports.items() if c != component and isinstance(p, dict)
             for n in p.values() if isinstance(n, int)}
    for name, port in given.items():
        if port in taken:
            raise ScaffoldError(f"port {port} ({name}) is already recorded for {taken[port]}")
    return dict(allocated, **given)


def _plan_adopted_skeleton(root: Path, component_dir: Path, planned: List[Tuple[Path, Path, Optional[str]]],
                           take: List[str], overwrite: bool, report: List[str]
                           ) -> List[Tuple[Path, Path, Optional[str]]]:
    """The skeleton files named in `take`; an `ABSENT` line for every other skeleton file the folder lacks."""
    by_rel = {t.relative_to(component_dir).as_posix(): (s, t, x) for s, t, x in planned}
    unknown = sorted(set(take) - set(by_rel))
    if unknown:
        raise ScaffoldError(f"--take names files the skeleton does not have: {', '.join(unknown)}")
    taken = []
    for rel, (source, target, text) in sorted(by_rel.items()):
        shown = target.relative_to(root).as_posix()
        if rel in take:
            if target.exists() and not overwrite:
                raise ScaffoldError(f"--take {rel}: {shown} exists; add --overwrite to replace it")
            report.append(f"TOOK {shown}" + (" (replaced)" if target.exists() else ""))
            taken.append((source, target, text))
        elif not target.exists():
            report.append(f"ABSENT {shown}")
    return taken


def _flat_facts(record: dict, skip: Tuple[str, ...] = (), prefix: str = "") -> List[str]:
    """`key=value` per leaf of a stack record, dotted for nested keys."""
    shown = []
    for key in sorted(record):
        if key in skip:
            continue
        value = record[key]
        if isinstance(value, dict):
            shown += _flat_facts(value, prefix=f"{prefix}{key}.")
        else:
            shown.append(f"{prefix}{key}={value}")
    return shown


def _take_only(root: Path, component: str, assets: Path, project: dict, take: List[str], overwrite: bool,
               report: List[str]) -> List[Path]:
    """`--take` on a component already adopted from the same plugin: write just the named skeleton files."""
    values = component_values(project, component)
    facts = stack_facts(assets)
    if facts.get("role") == "shared":
        values.update(shared_values(root, project, component, assets))
    skeleton = _plan_tree(assets / "skeleton", root / component, values) if (assets / "skeleton").is_dir() else []
    lines: List[str] = []
    planned = _plan_adopted_skeleton(root, root / component, skeleton, take, overwrite, lines)
    report.extend(line for line in lines if line.startswith("TOOK"))
    written = _write_planned(planned)
    _record_delivered(root, _blocks_of(root, written))
    return written


def add_component(root: Path, component: str, plugin_id: str, assets: Path, values: Dict[str, str],
                  report: Optional[List[str]] = None, adopt: bool = False, take: Optional[List[str]] = None,
                  ports_given: Optional[Dict[str, int]] = None, overwrite: bool = False) -> List[Path]:
    """Scaffold a component. `values` are the project's plus any inputs (`--value`); `report`, when given, gains a
    `WROTE <path> (was missing)` line per project file written, after a `KEPT <path>: …` line per project file
    skipped because the project's own contract already specifies its endpoint.

    `adopt` records an existing folder instead: no skeleton is written (each skeleton file the folder lacks is
    reported `ABSENT`, and `take` writes named ones), the component `CLAUDE.md` and rules are merged as
    `adopt_project` merges (`overwrite` replaces them, and lets `take` replace a file), and `ports_given`
    overrides the allocated ports."""
    root, assets = Path(root), Path(assets)
    if not adopt and (take or ports_given or overwrite):
        raise ScaffoldError("--take, --port and --overwrite need --adopt")
    if report is None:
        report = []
    if adopt:
        project_now = load_values(root) if (root / PROJECT_FILE).exists() else None
        recorded = (project_now or {}).get("components") or {}
        if take and not ports_given and isinstance(recorded, dict) and recorded.get(component) == plugin_id:
            return _take_only(root, component, assets, project_now, list(take), overwrite, report)
        _validate_adopted_folder(root, component, project_now)
    else:
        validate_component_name(root, component)
    facts = stack_facts(assets)
    for name, validate in INPUT_VALIDATORS.items():
        if name in values:
            validate(values[name])
    _refuse_reserved(facts, values)
    project = load_values(root) if (root / PROJECT_FILE).exists() else None
    if project is not None:
        project = _backfill_components(project, skip=component)
    ports = project.get("ports") if project is not None else None
    ports = dict(ports) if isinstance(ports, dict) else {}
    wanted = facts.get("ports")
    ports[component] = allocate_ports({"ports": ports}, wanted if isinstance(wanted, dict) else {})
    if ports_given:
        ports[component] = _given_ports(ports, component, ports[component], ports_given)
    values = component_values(dict(values, ports=ports), component)
    if facts.get("role") == "shared":
        values.update(shared_values(root, project or {}, component, assets))
    component_dir = root / component
    skeleton = _plan_tree(assets / "skeleton", component_dir, values) if (assets / "skeleton").is_dir() else []
    keel_files = []
    if (assets / "CLAUDE.md").exists():
        keel_files.append((assets / "CLAUDE.md", component_dir / "CLAUDE.md",
                           render((assets / "CLAUDE.md").read_text(encoding="utf-8"), values)))
    if (assets / "rules").is_dir():
        keel_files += _plan_tree(assets / "rules", root / ".claude" / "rules" / component, values)
    merged_files: Dict[Path, str] = {}
    if adopt:
        planned = _plan_adopted_skeleton(root, component_dir, skeleton, list(take or []), overwrite, report)
        whole, merged_files, lines, conflicts = _adopt_plan(root, keel_files, "", values, [], overwrite)
        if conflicts:
            raise ScaffoldError("nothing written:\n" + "\n".join(conflicts))
        report.extend(line for line in lines if not line.startswith("WROTE"))
        planned += whole
    else:
        planned = skeleton + keel_files
        clashes = [t for _, t, _ in planned if t.exists()]
        if clashes:
            raise ScaffoldError("refusing to overwrite: " + ", ".join(str(p.relative_to(root)) for p in clashes))
    kept: List[str] = []
    project_files = _plan_project_files(root, assets, facts, values, kept)  # only where missing: never a clash
    if adopt:  # they describe the skeleton's code (a ping endpoint), which an adopted folder may not have
        report.extend(f"ABSENT {target.relative_to(root).as_posix()} (project file; write it if the code has it)"
                      for _, target, _ in project_files)
        project_files = []
    record = _stack_record(facts, values)
    if adopt:
        record["adopted"] = True
        shown = _flat_facts(record, skip=("adopted", "kind", "role", "wires", "calls", "receivers", "client_alerts",
                                          "block_files", "client_label", "schemas"))
        if shown:
            report.append(f"FACTS {component}: {', '.join(shown)} — Keel's defaults: check each against the folder "
                          f"and correct stacks.{component} in .keel/project.json where it differs (remove one it "
                          "does not have)")

    edits: Dict[Path, str] = {}
    for asset_name, project_rel, block_id in BLOCK_INSERTS:
        asset, target = assets / asset_name, root / project_rel
        if asset.exists() and target.exists():
            edits[target] = insert_into_block(target.read_text(encoding="utf-8"), block_id,
                                              render(asset.read_text(encoding="utf-8"), values))
    settings_path = root / ".claude" / "settings.json"
    settings = _read_settings(settings_path)
    settings = merge_settings(settings, {"enabledPlugins": {plugin_id: True}})

    written = _write_planned(planned)
    for target, text in merged_files.items():
        target.write_text(text, encoding="utf-8")
    written += list(merged_files)
    extra = _write_planned(project_files)
    report.extend(kept)
    report.extend(f"WROTE {target.relative_to(root).as_posix()} (was missing)" for target in extra)
    for target, text in edits.items():
        target.write_text(text, encoding="utf-8")
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    _record_delivered(root, _blocks_of(root, written + extra))
    if project is not None:
        project["ports"] = ports
        stacks = project.get("stacks")
        project["stacks"] = dict(stacks if isinstance(stacks, dict) else {}, **{component: record})
        components = project.get("components")
        project["components"] = dict(components if isinstance(components, dict) else {}, **{component: plugin_id})
        (root / PROJECT_FILE).write_text(json.dumps(project, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return written + extra + list(edits) + [settings_path]


def _read_settings(settings_path: Path) -> dict:
    if not settings_path.exists():
        return {}
    try:
        settings = json.loads(settings_path.read_bytes().decode("utf-8"))
    except (ValueError, OSError) as error:
        raise ScaffoldError(f".claude/settings.json is not valid JSON ({error}); fix it (a merge conflict?)") from None
    if not isinstance(settings, dict):
        raise ScaffoldError(".claude/settings.json must be a JSON object")
    return settings


def enable_plugin(root: Path, plugin_id: str) -> Path:
    settings_path = Path(root) / ".claude" / "settings.json"
    settings = _read_settings(settings_path)
    settings = merge_settings(settings, {"enabledPlugins": {plugin_id: True}})
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    return settings_path


# --------------------------------------------------------------------------- upgrade


SETTINGS_REL = ".claude/settings.json"


def project_sources(root: Path, assets: Path) -> List[Source]:
    """Project files that carry Keel blocks, paired with their templates in `assets/project`."""
    root, assets = Path(root), Path(assets)
    try:
        values = load_values(root)
    except StoredValueError:
        raise
    except ScaffoldError:
        values = {}
    routing, sources = _routing(assets), []
    for template in sorted(p for p in (assets / "project").rglob("*") if p.is_file()):
        try:
            text = template.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = template.relative_to(assets / "project").as_posix()
        if "keel:begin" not in text and rel != SETTINGS_REL:
            continue
        rel = template.relative_to(assets / "project").as_posix()
        try:
            rel = render(rel, values)
        except ScaffoldError:
            pass
        sources.append(Source(root / rel, template, routing))
    return sources


def _backfill_component(root: Path, component: str, assets: Path, persist: bool) -> dict:
    """The project's values, with `stacks` and `ports` for a component that predates them filled from stack.json.

    Ports take their defaults: an existing component already runs on them, so nothing is allocated."""
    try:
        project = load_values(root)
    except StoredValueError:
        raise
    except ScaffoldError:
        return {}
    backfilled = _backfilled(project, component, assets)
    if persist and backfilled is not project:
        path = root / PROJECT_FILE
        stored = json.loads(path.read_bytes().decode("utf-8"))
        stored.update(ports=backfilled["ports"], stacks=backfilled["stacks"])
        path.write_text(json.dumps(stored, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return backfilled


def _backfilled(project: dict, component: str, assets: Path) -> dict:
    """`project` with the component's missing `stacks` and `ports` entries filled from stack.json (not written).

    An existing `stacks` record gains the keys stack.json has added since it was recorded (nested ones too, e.g.
    `wires.otel`, `roles.monitor`); a value the record has is never overwritten. A key the project removed by hand
    cannot be told from one it never had, so it comes back too, except in an adopted record: its facts were checked
    against the folder by hand (`FACTS`), so it is never backfilled. `project` itself is returned when nothing is
    missing."""
    stacks, ports = project.get("stacks"), project.get("ports")
    stacks = dict(stacks) if isinstance(stacks, dict) else {}
    ports = dict(ports) if isinstance(ports, dict) else {}
    try:
        facts = stack_facts(assets)
    except ScaffoldError:
        return project
    changed = component not in ports
    if changed:
        wanted = facts.get("ports")
        ports[component] = dict(wanted) if isinstance(wanted, dict) else {}
    merged = dict(project, ports=ports)
    record = _stack_record(facts, component_values(merged, component))
    existing = stacks.get(component)
    if isinstance(existing, dict) and existing.get("adopted"):
        stacks[component] = existing
    else:
        stacks[component] = _merge_missing(existing, record) if isinstance(existing, dict) else record
    if not changed and stacks[component] == existing:
        return project
    return dict(merged, stacks=stacks)


def _merge_missing(record: dict, facts: dict) -> dict:
    """A copy of `record` with the keys of `facts` it lacks, recursively for dicts; existing values win."""
    merged = dict(record)
    for key, value in facts.items():
        if key not in merged:
            merged[key] = value
        elif isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _merge_missing(merged[key], value)
    return merged


def _backfill_components(project: dict, skip: str) -> dict:
    """`project` with every recorded component that predates `stacks`/`ports` backfilled (a 0.1.1 project that has
    not run `keel upgrade`), so wiring candidates and port allocation see it. Facts only; no file is rendered."""
    components = project.get("components")
    for name, plugin_id in (components.items() if isinstance(components, dict) else []):
        if name == skip:
            continue
        assets = stack_assets(CORE_ROOT, plugin_id)
        if assets is not None:
            project = _backfilled(project, name, assets)
    return project


def component_sources(root: Path, component: str, assets: Path, persist: bool = True) -> List[Source]:
    """A component's block files with its own values. `persist=False` (state checks) leaves project.json alone."""
    root, assets = Path(root), Path(assets)
    project = _backfill_component(root, component, assets, persist)
    values = component_values(project, component)
    try:
        facts = stack_facts(assets)
    except ScaffoldError:
        facts = {}
    if facts.get("role") == "shared":
        values.update(shared_values(root, project, component, assets))
    sources = []
    if (assets / "CLAUDE.md").exists():
        sources.append(Source(root / component / "CLAUDE.md", assets / "CLAUDE.md", "", values))
    for template in sorted((assets / "rules").glob("*.md")) if (assets / "rules").is_dir() else []:
        sources.append(Source(root / ".claude" / "rules" / component / template.name, template, "", values))
    block_files = facts.get("block_files")
    for name in block_files if isinstance(block_files, list) else []:
        if isinstance(name, str):
            sources.append(Source(root / component / name, assets / "skeleton" / name, "", values))
    return sources


def _upgrade_settings(root: Path, project_file: Path, template_file: Path, rel: str) -> List[str]:
    try:
        keel_part = json.loads(render(template_file.read_text(encoding="utf-8"), load_values(root)))
        existing = json.loads(project_file.read_text(encoding="utf-8")) if project_file.exists() else {}
    except (ValueError, OSError) as error:
        return [f"skipped {rel}: not valid JSON ({error})"]
    merged = merge_settings(existing, keel_part)
    if merged == existing:
        return []
    project_file.parent.mkdir(parents=True, exist_ok=True)
    project_file.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    return ["settings: merged"]


def upgrade(root: Path, sources: List[Source]) -> List[str]:
    root, report = Path(root), []
    delivered = read_delivered(root)
    try:
        values = load_values(root)
    except StoredValueError:
        raise
    except ScaffoldError:
        values = {}
    ledger: Dict[str, List[str]] = {}
    project_values = values
    for project_file, template_file, routing, source_values in sources:
        values = dict(project_values, **source_values) if source_values else project_values
        rel = project_file.relative_to(root).as_posix()
        if rel == SETTINGS_REL:
            report.extend(_upgrade_settings(root, project_file, template_file, rel))
            continue
        if not project_file.exists():
            report.append(f"missing file {rel}")
            continue
        before = project_file.read_text(encoding="utf-8")
        template = template_file.read_text(encoding="utf-8")
        # Without a ledger entry every block already in the file counts as delivered.
        known = set(delivered[rel]) if delivered is not None and rel in delivered else set(blocks(before))
        changed = stale_blocks(before, template, routing, values)
        after, absent = refresh_blocks(before, template, routing, values)
        removed = [i for i in absent if i in known]
        new = [i for i in absent if i not in known]
        unmarked = [i for i in new if has_unmarked_content(before, template, routing, i, values)]
        new = [i for i in new if i not in unmarked]
        if new:
            after = add_missing_blocks(after, template, routing, new, values)
        if after != before:
            project_file.write_text(after, encoding="utf-8")
        if changed:
            report.append(f"updated {rel}: {', '.join(changed)}")
        report.extend(f"added block {block_id} to {rel}" for block_id in new)
        report.extend(f"removed by project: {block_id} in {rel}" for block_id in removed)
        report.extend(f"needs migration: {block_id} in {rel} (wrap the existing section in "
                      f"keel:begin/end {block_id} markers, then run keel upgrade)" for block_id in unmarked)
        ledger[rel] = list(blocks(after))
    _record_delivered(root, ledger)
    return report


# --------------------------------------------------------------------------- CLI


def pascal(name: str) -> str:
    return "".join(part.capitalize() for part in re.split(r"[-_\s]+", name) if part)


def default_base_pkg(name: str) -> str:
    return "com.example." + re.sub(r"[^a-z0-9]", "", name.lower())


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="keel", description="Keel project scaffolding and state")
    sub = parser.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new-project", help="create a Keel project in an empty folder")
    new.add_argument("--name", required=True, help="kebab-case app name, e.g. orders")
    new.add_argument("--base-pkg", help="base Java package (default com.example.<name>)")
    new.add_argument("--keel-repo", help="GitHub owner/name Keel is fetched from (default: $KEEL_REPO, else "
                     f"{DEFAULT_KEEL_REPO})")
    new.add_argument("--keel-ref", default=DEFAULT_KEEL_REF,
                     help="branch, tag or full commit SHA of Keel that CI installs (default stable)")
    new.add_argument("--root", default=".")
    new.add_argument("--assets", default=str(DEFAULT_ASSETS))

    adopt = sub.add_parser("adopt", help="bring an existing repository under Keel")
    adopt.add_argument("--name", required=True, help="kebab-case app name, e.g. orders")
    adopt.add_argument("--base-pkg", help="base Java package (default com.example.<name>)")
    adopt.add_argument("--keel-repo", help="GitHub owner/name Keel is fetched from (default: $KEEL_REPO, else "
                       f"{DEFAULT_KEEL_REPO})")
    adopt.add_argument("--keel-ref", default=DEFAULT_KEEL_REF)
    adopt.add_argument("--replace", action="append", default=[], metavar="PATH",
                       help="take Keel's version of this existing file (repeatable)")
    adopt.add_argument("--overwrite", action="store_true",
                       help="take Keel's version of every existing file Keel writes (settings are still merged)")
    adopt.add_argument("--default-branch", help="the repository's default branch (default: origin/HEAD, else a "
                       "local main or master, else the current branch)")
    adopt.add_argument("--root", default=".")
    adopt.add_argument("--assets", default=str(DEFAULT_ASSETS))

    add = sub.add_parser("add-component", help="scaffold a component from a stack plugin's assets")
    add.add_argument("component", help="folder name, e.g. api")
    add.add_argument("--plugin", required=True, help="plugin id to enable, e.g. keel-spring-boot@keel")
    add.add_argument("--assets", required=True, help="the stack plugin's assets/component directory")
    add.add_argument("--value", action="append", default=[], metavar="NAME=VALUE",
                     help="an input the stack's templates use, e.g. bundle_id=com.example.orders.app (repeatable)")
    add.add_argument("--adopt", action="store_true",
                     help="record an existing folder as the component: no skeleton is written")
    add.add_argument("--take", action="append", default=[], metavar="PATH",
                     help="with --adopt: also write this skeleton file (path inside the folder; repeatable)")
    add.add_argument("--port", action="append", default=[], metavar="NAME=PORT",
                     help="with --adopt: the host port the component already uses (repeatable)")
    add.add_argument("--overwrite", action="store_true",
                     help="with --adopt: replace the component CLAUDE.md and rules, and let --take replace files")
    add.add_argument("--root", help="project root (default: the Keel project containing the current folder)")

    suggest = sub.add_parser("suggest-component", help="print a free folder name for a stack's component")
    where = suggest.add_mutually_exclusive_group(required=True)
    where.add_argument("--adopt", action="store_true",
                       help="print `<folder> <plugin>` for each existing folder a stack recognises")
    where.add_argument("--assets", help="the stack plugin's assets/component directory")
    where.add_argument("--plugin", help="plugin id, e.g. keel-postgres@keel; its assets are looked up next to keel-core")
    suggest.add_argument("--root", help="project root (default: the Keel project containing the current folder)")

    enable = sub.add_parser("enable-plugin", help="enable a plugin in .claude/settings.json")
    enable.add_argument("plugin")
    enable.add_argument("--root", help="project root (default: the Keel project containing the current folder)")

    up = sub.add_parser("upgrade", help="refresh Keel-owned blocks from the current templates")
    up.add_argument("--assets", default=str(DEFAULT_ASSETS))
    up.add_argument("--component", action="append", nargs=2, metavar=("NAME", "ASSETS"), default=[],
                    help="also refresh a component: folder name and its plugin's assets/component directory")
    up.add_argument("--root", help="project root (default: the Keel project containing the current folder)")

    _register_extra_commands(sub)
    args = parser.parse_args(argv)
    try:
        root = Path(args.root) if args.command in ("new-project", "adopt") else None
        if args.command in ("add-component", "suggest-component", "enable-plugin", "upgrade"):
            root = resolve_root(args.root)
        if args.command == "new-project":
            values = {"app_name": args.name, "AppName": pascal(args.name),
                      "base_pkg": args.base_pkg or default_base_pkg(args.name), "keel_repo": resolve_keel_repo(args.keel_repo),
                      "keel_ref": args.keel_ref}
            written = new_project(root, values, Path(args.assets))
            print(f"CREATED {len(written)} files in {root.resolve()}")
        elif args.command == "adopt":
            values = {"app_name": args.name, "AppName": pascal(args.name),
                      "base_pkg": args.base_pkg or default_base_pkg(args.name),
                      "keel_repo": resolve_keel_repo(args.keel_repo), "keel_ref": args.keel_ref}
            if args.default_branch:
                values["default_branch"] = args.default_branch
            for line in adopt_project(root, values, Path(args.assets), args.replace, args.overwrite):
                print(line)
            print(f"ADOPTED {args.name} in {root.resolve()}")
        elif args.command == "add-component":
            project, report = load_values(root), []
            values = dict(project, **parse_inputs(args.value, project))
            written = add_component(root, args.component, args.plugin, Path(args.assets), values, report=report,
                                    adopt=args.adopt, take=args.take, ports_given=parse_ports(args.port),
                                    overwrite=args.overwrite)
            verb = "ADOPTED" if args.adopt else "ADDED"
            print(f"{verb} {args.component}: {len(written)} files written or updated")
            for line in report:
                print(line)
        elif args.command == "suggest-component" and args.adopt:
            suggestions = adopt_suggestions(root, installed_stacks(CORE_ROOT))
            for folder, plugin_id in suggestions:
                print(f"{folder} {plugin_id}")
            if not suggestions:
                print("NONE no folder matches a stack's adopt hints")
        elif args.command == "suggest-component":
            assets = Path(args.assets) if args.assets else stack_assets(CORE_ROOT, args.plugin)
            if assets is None:
                raise ScaffoldError(f"cannot find the assets of {args.plugin}: is the plugin installed and reloaded?")
            print(suggest_component_name(root, stack_component(assets)))
        elif args.command == "enable-plugin":
            enable_plugin(root, args.plugin)
            print(f"ENABLED {args.plugin} — run /reload-plugins to load it")
        elif args.command == "upgrade":
            sources = project_sources(root, Path(args.assets))
            for name, component_assets in args.component:
                sources += component_sources(root, name, Path(component_assets))
            report = upgrade(root, sources)
            print("\n".join(report) if report else "UP TO DATE")
        else:
            return _run_extra_command(args)
    except ScaffoldError as error:
        print(f"ERROR {error}")
        return 1
    return 0


# Commands contributed by other modules (state, checkpoint) register here to keep one `keel` entry point.
_EXTRA_COMMANDS: Dict[str, "object"] = {}


def _register_extra_commands(sub: "argparse._SubParsersAction") -> None:
    for register, _ in _EXTRA_COMMANDS.values():
        register(sub)


def _run_extra_command(args: argparse.Namespace) -> int:
    _, run = _EXTRA_COMMANDS[args.command]
    return run(args)


def extra_command(name: str, register, run) -> None:
    _EXTRA_COMMANDS[name] = (register, run)


if __name__ == "__main__":
    sys.exit(main())
