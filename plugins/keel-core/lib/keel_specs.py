#!/usr/bin/env python3
"""Spec tooling for the combined OpenSpec + Superpowers format.

Commands: check, pins <plan>, coverage <change>, archive <change>. See docs/specs/README.md.
Standard library only; runs on Python 3.9+.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple
from xml.etree import ElementTree

import keel_components
import keel_scaffold

REQUIREMENT_PREFIX = "### Requirement:"
SCENARIO_PREFIX = "#### Scenario:"
REQUIRED_DESIGN_SECTIONS = ("Why", "What changes", "Goals / Non-goals / Anti-goals", "Locked decisions",
                            "Testing", "Builder's discretion")
DESIGN_LINE_BUDGET = 250
WHY_LINE_BUDGET = 5
SCENARIO_BULLET_BUDGET = 4
SPECS_DIR = Path("docs/specs")
DELTA_SECTIONS = ("ADDED Requirements", "MODIFIED Requirements", "REMOVED Requirements", "RENAMED Requirements")


@dataclass
class Scenario:
    name: str
    lines: List[str]


@dataclass
class Requirement:
    name: str
    raw: str
    body: str
    scenarios: List[Scenario]


@dataclass
class Spec:
    header: str
    purpose: Optional[str]
    requirements: List[Requirement]


@dataclass
class Removal:
    name: str
    reason: Optional[str]
    migration: Optional[str]


@dataclass
class Rename:
    old: str
    new: str


@dataclass
class Delta:
    purpose: Optional[str] = None
    added: List[Requirement] = field(default_factory=list)
    modified: List[Requirement] = field(default_factory=list)
    removed: List[Removal] = field(default_factory=list)
    renamed: List[Rename] = field(default_factory=list)
    unknown_sections: List[str] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)

    def has_operations(self) -> bool:
        return bool(self.purpose or self.added or self.modified or self.removed or self.renamed)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def _read(path: Path, out: Optional["_Reporter"] = None) -> Optional[str]:
    """Read a spec file as strict UTF-8; report an error issue (and return None) when it is not valid."""
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        if out is not None:
            out.error(path, "not valid UTF-8")
        return None


def _lines(text: str) -> List[str]:
    """Split into lines, dropping CRs and HTML comments (newlines inside comments are kept)."""
    text = HTML_COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text.replace("\r", ""))
    return text.split("\n")


def _structural(lines: List[str]) -> Iterator[Tuple[int, str]]:
    """Yield (index, stripped line) for lines outside fenced code blocks."""
    in_fence = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield i, stripped


def _heading_name(stripped: str, prefix: str) -> Optional[str]:
    if stripped.startswith(prefix):
        return stripped[len(prefix):].strip()
    return None


def _sections(lines: List[str]) -> List[Tuple[Optional[str], int, int]]:
    """Split on level-2 headings. Returns (title or None for preamble, start, end) with start after the heading."""
    marks = [(i, s[3:].strip()) for i, s in _structural(lines) if s.startswith("## ")]
    result: List[Tuple[Optional[str], int, int]] = []
    first = marks[0][0] if marks else len(lines)
    result.append((None, 0, first))
    for n, (i, title) in enumerate(marks):
        end = marks[n + 1][0] if n + 1 < len(marks) else len(lines)
        result.append((title, i + 1, end))
    return result


def _requirements(lines: List[str], start: int, end: int) -> List[Requirement]:
    window = lines[start:end]
    heads = [i for i, s in _structural(window) if _heading_name(s, REQUIREMENT_PREFIX) is not None]
    reqs = []
    for n, h in enumerate(heads):
        stop = heads[n + 1] if n + 1 < len(heads) else len(window)
        block = window[h:stop]
        while block and not block[-1].strip():
            block.pop()
        name = _heading_name(block[0].strip(), REQUIREMENT_PREFIX) or ""
        scen_heads = [i for i, s in _structural(block) if _heading_name(s, SCENARIO_PREFIX) is not None]
        body_end = scen_heads[0] if scen_heads else len(block)
        scenarios = []
        for m, sh in enumerate(scen_heads):
            s_stop = scen_heads[m + 1] if m + 1 < len(scen_heads) else len(block)
            scenarios.append(Scenario(
                name=_heading_name(block[sh].strip(), SCENARIO_PREFIX) or "",
                lines=[stripped for _, stripped in _structural(block[sh + 1:s_stop]) if stripped],
            ))
        reqs.append(Requirement(
            name=name,
            raw="\n".join(block),
            body="\n".join(block[1:body_end]).strip(),
            scenarios=scenarios,
        ))
    return reqs


def _text(lines: List[str], start: int, end: int) -> str:
    return "\n".join(lines[start:end]).strip()


def parse_spec(text: str) -> Spec:
    lines = _lines(text)
    header, purpose, requirements = "", None, []
    for title, start, end in _sections(lines):
        if title is None:
            header = _text(lines, start, end)
        elif title == "Purpose":
            purpose = _text(lines, start, end)
        elif title == "Requirements":
            requirements.extend(_requirements(lines, start, end))
    return Spec(header=header, purpose=purpose, requirements=requirements)


def _field(lines: List[str], label: str) -> Optional[str]:
    pattern = re.compile(r"\*\*" + label + r":\*\*\s*(.*)")
    for line in lines:
        match = pattern.search(line)
        if match:
            return match.group(1).strip() or None
    return None


def _removals(lines: List[str], start: int, end: int) -> List[Removal]:
    removals = []
    for req in _requirements(lines, start, end):
        block = req.raw.split("\n")
        removals.append(Removal(req.name, _field(block, "Reason"), _field(block, "Migration")))
    return removals


RENAME_LINE = re.compile(r"^-\s*(FROM|TO):\s*(.+)$")


def _rename_target(value: str) -> str:
    value = value.strip().strip("`").strip()
    return _heading_name(value, REQUIREMENT_PREFIX) or value


def _renames(lines: List[str], start: int, end: int, problems: List[str]) -> List[Rename]:
    renames, pending = [], None
    for _, stripped in _structural(lines[start:end]):
        if not stripped:
            continue
        match = RENAME_LINE.match(stripped)
        if not match:
            problems.append(f"unrecognised line in RENAMED: '{stripped}' (expected '- FROM: <name>' / '- TO: <name>')")
            continue
        kind, name = match.group(1), _rename_target(match.group(2))
        if kind == "FROM":
            if pending is not None:
                problems.append(f"RENAMED FROM '{pending}' has no matching TO")
            pending = name
        elif pending is None:
            problems.append(f"RENAMED TO '{name}' has no matching FROM")
        else:
            renames.append(Rename(pending, name))
            pending = None
    if pending is not None:
        problems.append(f"RENAMED FROM '{pending}' has no matching TO")
    return renames


def _stray_headings(lines: List[str], start: int, end: int) -> List[str]:
    stray = []
    for _, stripped in _structural(lines[start:end]):
        if stripped.startswith("#") and _heading_name(stripped, REQUIREMENT_PREFIX) is None \
                and _heading_name(stripped, SCENARIO_PREFIX) is None:
            stray.append(f"unrecognised heading '{stripped}' (expected '{REQUIREMENT_PREFIX}' or '{SCENARIO_PREFIX}')")
    return stray


def parse_delta(text: str) -> Delta:
    lines = _lines(text)
    delta = Delta()
    for title, start, end in _sections(lines):
        if title is None:
            continue
        if title == "Purpose":
            delta.purpose = _text(lines, start, end)
        elif title == "ADDED Requirements":
            delta.added.extend(_requirements(lines, start, end))
            delta.problems.extend(_stray_headings(lines, start, end))
        elif title == "MODIFIED Requirements":
            delta.modified.extend(_requirements(lines, start, end))
            delta.problems.extend(_stray_headings(lines, start, end))
        elif title == "REMOVED Requirements":
            delta.removed.extend(_removals(lines, start, end))
            delta.problems.extend(_stray_headings(lines, start, end))
        elif title == "RENAMED Requirements":
            delta.renamed.extend(_renames(lines, start, end, delta.problems))
        else:
            delta.unknown_sections.append(title)
    return delta


# --------------------------------------------------------------------------- check


@dataclass
class Issue:
    level: str
    path: str
    message: str


class _Reporter:
    def __init__(self, root: Path):
        self.root = root
        self.issues: List[Issue] = []

    def _rel(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.root))
        except ValueError:
            return str(path)

    def error(self, path: Path, message: str) -> None:
        self.issues.append(Issue("error", self._rel(path), message))

    def warning(self, path: Path, message: str) -> None:
        self.issues.append(Issue("warning", self._rel(path), message))

    def info(self, path: Path, message: str) -> None:
        self.issues.append(Issue("info", self._rel(path), message))


def _check_requirements(reqs: List[Requirement], path: Path, out: _Reporter) -> None:
    names, slugs = set(), {}
    for req in reqs:
        if req.name in names:
            out.error(path, f"duplicate requirement '{req.name}'")
        names.add(req.name)
        if "SHALL" not in req.body:
            out.error(path, f"requirement '{req.name}' must state its behaviour with SHALL")
        if not req.scenarios:
            out.error(path, f"requirement '{req.name}' has no scenario")
        for scen in req.scenarios:
            text = "\n".join(scen.lines)
            for keyword in ("WHEN", "THEN"):
                if f"**{keyword}**" not in text:
                    out.error(path, f"scenario '{scen.name}' in '{req.name}' has no **{keyword}** bullet")
            bullets = sum(1 for line in scen.lines if line.strip().startswith("-"))
            if bullets > SCENARIO_BULLET_BUDGET:
                out.warning(path, f"scenario '{scen.name}' has {bullets} bullets (budget {SCENARIO_BULLET_BUDGET})")
            key = slug(scen.name)
            if not key:
                out.error(path, f"scenario '{scen.name}' in '{req.name}' has an empty slug"
                                " (use letters or digits so it can be tagged)")
                continue
            if key in slugs:
                out.error(path, f"duplicate scenario slug '{key}' ('{slugs[key]}' and '{scen.name}')")
            slugs[key] = scen.name


def _capability_path(root: Path, capability: str) -> Path:
    return root / SPECS_DIR / "capabilities" / capability / "spec.md"


CAPABILITY_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def _check_capability_name(name: str, path: Path, out: _Reporter) -> None:
    if not CAPABILITY_NAME.match(name):
        out.error(path, f"capability folder '{name}' must be lowercase kebab-case (a-z, 0-9, -) so its scenarios"
                        " can be tagged spec:<capability>/<scenario>")


def _check_capability(path: Path, out: _Reporter) -> None:
    _check_capability_name(path.parent.name, path, out)
    text = _read(path, out)
    if text is None:
        return
    lines = _lines(text)
    for title, start, end in _sections(lines):
        if title is None or title == "Purpose":
            continue
        if title != "Requirements":
            out.error(path, f"unknown section '## {title}' (capability specs have only ## Purpose and ## Requirements;"
                            " archive would drop it)")
            continue
        for _, stripped in _structural(lines[start:end]):
            if _heading_name(stripped, REQUIREMENT_PREFIX) is not None:
                break
            if stripped:
                out.error(path, f"content before the first requirement in ## Requirements: '{stripped}'"
                                " (archive would drop it)")
                break
    spec = parse_spec(text)
    if not spec.purpose:
        out.error(path, "missing ## Purpose")
    _check_requirements(spec.requirements, path, out)


def _check_design(change_dir: Path, out: _Reporter) -> None:
    path = change_dir / "design.md"
    if not path.exists():
        out.error(change_dir, "missing design.md")
        return
    text = _read(path, out)
    if text is None:
        return
    lines = _lines(text)
    for label in ("Status", "Version"):
        if f"**{label}:**" not in text:
            out.error(path, f"header is missing **{label}:**")
    sections = {title: (start, end) for title, start, end in _sections(lines) if title}
    for required in REQUIRED_DESIGN_SECTIONS:
        if required not in sections:
            out.error(path, f"design is missing section '## {required}'")
    if len(lines) > DESIGN_LINE_BUDGET:
        out.warning(path, f"design is {len(lines)} lines (budget {DESIGN_LINE_BUDGET})")
    if "Why" in sections:
        start, end = sections["Why"]
        why = [ln for ln in lines[start:end] if ln.strip()]
        if len(why) > WHY_LINE_BUDGET:
            out.warning(path, f"## Why is {len(why)} lines (budget {WHY_LINE_BUDGET})")


def _check_delta(root: Path, capability: str, path: Path, out: _Reporter) -> None:
    _check_capability_name(capability, path, out)
    delta_text = _read(path, out)
    if delta_text is None:
        return
    delta = parse_delta(delta_text)
    for title in delta.unknown_sections:
        out.error(path, f"unknown section '## {title}' (expected Purpose or {', '.join(DELTA_SECTIONS)})")
    for problem in delta.problems:
        out.error(path, problem)
    if not delta.has_operations():
        out.error(path, "delta has no operations (expected ADDED, MODIFIED, REMOVED or RENAMED requirements)")
    _check_requirements(delta.added + delta.modified, path, out)
    for removal in delta.removed:
        if not removal.reason:
            out.error(path, f"removed requirement '{removal.name}' needs **Reason:**")
        if not removal.migration:
            out.error(path, f"removed requirement '{removal.name}' needs **Migration:**")
    cap_path = _capability_path(root, capability)
    if cap_path.exists():
        current_text = _read(cap_path, out)
        if current_text is None:
            return
        current = parse_spec(current_text)
        where = f"capabilities/{capability}"
        before = len(out.issues)
        names = [r.name for r in current.requirements]
        for rename in delta.renamed:
            if rename.old not in names:
                out.error(path, f"requirement '{rename.old}' does not exist in {where}")
            else:
                names[names.index(rename.old)] = rename.new
        for name in [r.name for r in delta.modified] + [r.name for r in delta.removed]:
            if name not in names:
                out.error(path, f"requirement '{name}' does not exist in {where} (after renames)")
        for req in delta.added:
            if req.name in names:
                out.error(path, f"requirement '{req.name}' already exists in {where}")
        if len(out.issues) == before:
            _check_merged(current, delta, capability, path, out)
    else:
        if not delta.purpose:
            out.error(path, f"new capability '{capability}' needs a ## Purpose")
        if delta.modified or delta.removed or delta.renamed:
            out.error(path, f"new capability '{capability}' may contain only ADDED requirements")


def _check_merged(current: Spec, delta: Delta, capability: str, path: Path, out: _Reporter) -> None:
    """Dry-run the archive and check scenario slugs stay unique across the whole capability."""
    try:
        merged = apply_delta(current, delta, capability)
    except ArchiveConflict as conflict:
        out.error(path, str(conflict))
        return
    changed = {r.name for r in delta.added + delta.modified}
    existing_slugs = {slug(s.name): (r.name, s.name)
                      for r in merged.requirements if r.name not in changed for s in r.scenarios}
    for req in delta.added + delta.modified:
        for scen in req.scenarios:
            key = slug(scen.name)
            if key in existing_slugs:
                other_req, other_scen = existing_slugs[key]
                out.error(path, f"duplicate scenario slug '{key}': '{scen.name}' clashes with '{other_scen}'"
                                f" in '{other_req}' (capabilities/{capability})")


def _active_changes(root: Path) -> List[Path]:
    changes = root / SPECS_DIR / "changes"
    if not changes.is_dir():
        return []
    return sorted(p for p in changes.iterdir() if p.is_dir() and p.name not in ("archive", "_templates"))


def active_deltas_elsewhere(root: Path, capability: str) -> List[str]:
    """"<branch>:<change>" for active changes with a delta for capability on other local branches or worktrees."""
    mine = keel_scaffold.current_branch(root)
    here = root.resolve()
    found: List[str] = []
    seen = {mine} if mine else set()
    top = keel_scaffold.git(root, "rev-parse", "--show-toplevel")
    if top is None:
        return found
    try:
        relative = here.relative_to(Path(top.strip()).resolve())
    except ValueError:
        relative = Path(".")
    for path, branch in keel_scaffold.worktrees(root):
        if branch is None or branch in seen:
            continue
        seen.add(branch)
        try:
            other = (path / relative).resolve()
            if other == here:
                continue
            for change in _active_changes(other):
                if (change / "specs" / capability / "spec.md").is_file():
                    found.append(f"{branch}:{change.name}")
        except OSError:
            continue
    refs = keel_scaffold.git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads") or ""
    for branch in refs.splitlines():
        if not branch or branch in seen:
            continue
        seen.add(branch)
        if keel_scaffold.git(root, "merge-base", "--is-ancestor", branch, "HEAD") is not None:
            continue  # already merged into this tree
        changes = relative / SPECS_DIR / "changes"
        tree = keel_scaffold.git(root, "ls-tree", "-r", "--name-only", "--full-tree", branch, "--",
                                 changes.as_posix())
        for line in (tree or "").splitlines():
            parts = Path(line).relative_to(changes).parts
            if (len(parts) == 4 and parts[1] == "specs" and parts[2] == capability and parts[3] == "spec.md"
                    and parts[0] not in ("archive", "_templates")):
                found.append(f"{branch}:{parts[0]}")
    return found


def _delta_files(change_dir: Path) -> List[Tuple[str, Path]]:
    specs_dir = change_dir / "specs"
    if not specs_dir.is_dir():
        return []
    return sorted((p.parent.name, p) for p in specs_dir.glob("*/spec.md"))


def check(root: Path) -> List[Issue]:
    root = Path(root)
    out = _Reporter(root)
    capabilities = root / SPECS_DIR / "capabilities"
    if capabilities.is_dir():
        for path in sorted(capabilities.glob("*/spec.md")):
            _check_capability(path, out)
    for change_dir in _active_changes(root):
        _check_design(change_dir, out)
        deltas = _delta_files(change_dir)
        if not deltas:
            out.warning(change_dir, "change has no delta specs")
        for capability, path in deltas:
            _check_delta(root, capability, path, out)
    _check_contract_versions(root, out)
    return out.issues


CONTRACTS_DIR = Path("docs/contracts")


def _check_contract_versions(root: Path, out: _Reporter) -> None:
    """Warn on a contract with no **Version:** line: a plan cannot pin it, and `pins` would not check it."""
    contracts = root / CONTRACTS_DIR
    if not contracts.is_dir():
        return
    for path in sorted(contracts.glob("*.md")):
        if path.name == "README.md":
            continue
        text = _read(path, out)
        if text is not None and not VERSION_LINE.search(text):
            out.warning(path, "contract has no **Version:** line; a plan cannot pin it (docs/contracts/README.md)")


# --------------------------------------------------------------------------- archive


class ArchiveConflict(Exception):
    def __init__(self, message: str, issues: Optional[List[Issue]] = None):
        super().__init__(message)
        self.issues = issues or []


def _index(reqs: List[Requirement], name: str) -> int:
    for i, req in enumerate(reqs):
        if req.name == name:
            return i
    return -1


def _renamed(req: Requirement, new_name: str) -> Requirement:
    lines = req.raw.split("\n")
    lines[0] = f"{REQUIREMENT_PREFIX} {new_name}"
    return Requirement(name=new_name, raw="\n".join(lines), body=req.body, scenarios=req.scenarios)


def apply_delta(spec: Optional[Spec], delta: Delta, capability: str) -> Spec:
    where = f"capabilities/{capability}"
    if spec is None:
        spec = Spec(header=f"# {capability} Specification", purpose=delta.purpose, requirements=[])
    reqs = list(spec.requirements)
    for rename in delta.renamed:
        i = _index(reqs, rename.old)
        if i < 0:
            raise ArchiveConflict(f"cannot rename '{rename.old}': it does not exist in {where}")
        if _index(reqs, rename.new) >= 0:
            raise ArchiveConflict(f"cannot rename '{rename.old}' to '{rename.new}': '{rename.new}' already exists in {where}")
        reqs[i] = _renamed(reqs[i], rename.new)
    for removal in delta.removed:
        i = _index(reqs, removal.name)
        if i < 0:
            raise ArchiveConflict(f"cannot remove '{removal.name}': it does not exist in {where}")
        del reqs[i]
    for req in delta.modified:
        i = _index(reqs, req.name)
        if i < 0:
            raise ArchiveConflict(f"cannot modify '{req.name}': it does not exist in {where}")
        reqs[i] = req
    for req in delta.added:
        if _index(reqs, req.name) >= 0:
            raise ArchiveConflict(f"cannot add '{req.name}': it already exists in {where}")
        reqs.append(req)
    return Spec(header=spec.header, purpose=delta.purpose or spec.purpose, requirements=reqs)


def render_spec(spec: Spec, last_changed_by: str) -> str:
    header = [ln for ln in spec.header.split("\n") if "**Last changed by:**" not in ln]
    title_at = next((i for i, ln in enumerate(header) if ln.startswith("# ")), None)
    title = header.pop(title_at) if title_at is not None else None
    while header and not header[0].strip():
        header.pop(0)
    top = ([title, ""] if title else []) + [f"- **Last changed by:** {last_changed_by}"] + header
    while top and not top[-1].strip():
        top.pop()
    parts = ["\n".join(top), "## Purpose\n" + (spec.purpose or ""), "## Requirements"]
    body = "\n\n".join(req.raw.rstrip("\n") for req in spec.requirements)
    return "\n\n".join(parts) + "\n" + body + "\n"


def archive(root: Path, change: str) -> List[Path]:
    root = Path(root)
    changes = root / SPECS_DIR / "changes"
    change_dir = changes / change
    target = changes / "archive" / change
    if change == "archive" or not change_dir.is_dir():
        raise ArchiveConflict(f"no active change '{change}' under {SPECS_DIR / 'changes'}")
    if target.exists():
        raise ArchiveConflict(f"{target.relative_to(root)} already exists")
    problems = [i for i in check(root) if i.level == "error"]
    if problems:
        raise ArchiveConflict("check has errors; fix them before archiving", problems)
    last_changed_by = f"changes/archive/{change}"
    pending = []
    for capability, path in _delta_files(change_dir):
        cap_path = _capability_path(root, capability)
        current = parse_spec(_read(cap_path) or "") if cap_path.exists() else None
        updated = apply_delta(current, parse_delta(_read(path) or ""), capability)
        pending.append((cap_path, render_spec(updated, last_changed_by)))
    for cap_path, text in pending:
        cap_path.parent.mkdir(parents=True, exist_ok=True)
        cap_path.write_text(text)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(change_dir), str(target))
    return [cap_path for cap_path, _ in pending]


# --------------------------------------------------------------------------- pins


@dataclass
class Pin:
    path: str
    version: str
    sha: str


def parse_pins(plan_text: str) -> Tuple[Optional[str], List[Pin]]:
    change_match = re.search(r"\*\*Change:\*\*\s*`?([^`\s]+)`?", plan_text)
    change = change_match.group(1) if change_match else None
    lines = _lines(plan_text)
    found: List[Pin] = []
    for title, start, end in _sections(lines):
        if title != "Pinned inputs":
            continue
        for _, stripped in _structural(lines[start:end]):
            if not stripped.startswith("|"):
                continue
            cells = [c.strip().strip("`").strip() for c in stripped.strip("|").split("|")]
            if len(cells) < 3 or cells[0].lower() == "input" or set("".join(cells)) <= set("-: "):
                continue
            found.append(Pin(path=cells[0], version=cells[1], sha=cells[2]))
    return change, found


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, errors="replace",
                          check=False)


def _git_show(root: Path, spec: str, path: Path, out: "_Reporter") -> Optional[str]:
    """`git show <spec>` decoded as strict UTF-8; None when missing or (with an error issue) not valid UTF-8."""
    shown = subprocess.run(["git", "-C", str(root), "show", spec], capture_output=True, check=False)
    if shown.returncode != 0:
        return None
    try:
        return shown.stdout.decode("utf-8")
    except UnicodeDecodeError:
        out.error(path, f"not valid UTF-8 (as committed: {spec})")
        return None


SHA_PATTERN = re.compile(r"^[0-9a-fA-F]{7,40}$")
VERSION_LINE = re.compile(r"\*\*Version:\*\*\s*`?([^`\s]+)`?")


def _check_pin_version(root: Path, pin: Pin, target: Path, out: _Reporter) -> None:
    """The pinned Version must equal the file's **Version:** line at HEAD (files without one are not checked)."""
    shown = _git_show(root, f"HEAD:{pin.path}", target, out)
    if shown is None:
        return
    match = VERSION_LINE.search(shown)
    if match and match.group(1).lstrip("v") != pin.version.lstrip("v"):
        out.error(target, f"pinned Version {pin.version} but the file is at Version {match.group(1)};"
                          " refresh the pin")


def pins(root: Path, plan: Path) -> List[Issue]:
    root = Path(root)
    out = _Reporter(root)
    plan_path = plan if Path(plan).is_absolute() else root / plan
    if not plan_path.exists():
        out.error(plan_path, "plan file not found")
        return out.issues
    plan_text = _read(plan_path, out)
    if plan_text is None:
        return out.issues
    change, pin_list = parse_pins(plan_text)
    if change:
        change_path = root / change.rstrip("/")
        archived = root / SPECS_DIR / "changes" / "archive" / change_path.name
        if archived.exists() and (not change_path.exists() or change_path == archived):
            out.info(plan_path, f"change archived ({archived.relative_to(root)}); pins are historical")
            return out.issues
    if not pin_list:
        out.error(plan_path, "plan has no ## Pinned inputs table rows")
        return out.issues
    try:
        inside = _git(root, "rev-parse", "--is-inside-work-tree")
    except FileNotFoundError:
        out.error(plan_path, "git is not installed")
        return out.issues
    if inside.returncode != 0:
        out.error(plan_path, f"not a git repository: {root}")
        return out.issues
    for pin in pin_list:
        target = root / pin.path
        if pin.sha.lower() == "new":
            if target.exists():
                out.error(target, "pinned as new but it already exists (another change created it);"
                                  " amend the spec and pin its commit")
            continue
        if not SHA_PATTERN.match(pin.sha):
            out.error(target, f"pin a commit SHA, not '{pin.sha}' (symbolic refs move)")
            continue
        if _git(root, "cat-file", "-e", f"{pin.sha}^{{commit}}").returncode != 0:
            out.error(target, f"unknown commit {pin.sha}")
            continue
        if not target.exists():
            out.error(target, f"pinned file is missing (pinned at {pin.sha})")
            continue
        if _git(root, "cat-file", "-e", f"{pin.sha}:{pin.path}").returncode != 0:
            out.error(target, f"pinned file is absent at {pin.sha}; pin a commit that contains it")
            continue
        diff = _git(root, "diff", "--quiet", pin.sha, "--", pin.path)
        if diff.returncode == 1:
            out.error(target, f"changed since {pin.sha}; amend the spec/plan and refresh the pin")
        elif diff.returncode != 0:
            out.error(target, f"git diff failed: {diff.stderr.strip()}")
        else:
            _check_pin_version(root, pin, target, out)
    return out.issues


# --------------------------------------------------------------------------- coverage

SKIPPED_DIRS = {"build", ".build", "DerivedData", "Pods", "node_modules", ".git", ".gradle"}
TEST_EXTENSIONS = {".java", ".kt", ".kts", ".swift"}
TAG_PATTERNS = (
    re.compile(r'@Tag\(\s*"spec:([a-z0-9-]+/[a-z0-9-]+)"\s*\)'),
    re.compile(r'\.spec\(\s*"([a-z0-9-]+/[a-z0-9-]+)"\s*\)'),
    re.compile(r'@Test\(\s*"spec:([a-z0-9-]+/[a-z0-9-]+)[\s"]'),
)
DISABLED_PATTERN = re.compile(r"@Disabled\b|\.disabled\b")
METHOD_PATTERN = re.compile(r"\b(?:void|fun|func)\s+(?:`([^`]+)`|(\w+))\s*\(")
CLASS_PATTERN = re.compile(r"\b(?:class|struct)\s+(\w+)")
PACKAGE_PATTERN = re.compile(r"^\s*package\s+([\w.]+)", re.MULTILINE)
MAX_SCAN_BYTES = 2_000_000


@dataclass
class TestRef:
    __test__ = False  # not a pytest/unittest test class despite the name

    path: Path
    cls: str
    method: Optional[str]
    disabled: bool
    problem: Optional[str] = None  # set when the file could not be parsed reliably (then `disabled` is True too)


def _in_test_source_set(rel_parts: Tuple[str, ...]) -> bool:
    """Gradle test source sets (src/test, src/integrationTest, src/<x>Test) and Swift `…Tests` folders."""
    folders = rel_parts[:-1]
    source_sets = [after for before, after in zip(folders, folders[1:]) if before == "src"]
    return (any(s == "test" or s.endswith("Test") for s in source_sets)
            or any(f.endswith("Tests") for f in folders))


LANGUAGES = {".java": "java", ".kt": "kotlin", ".kts": "kotlin", ".swift": "swift"}
CHAR_LITERAL = re.compile(r"'(?:[^'\\\n]|\\(?:u[0-9a-fA-F]{4}|[0-7]{1,3}|[^\n]))'")
BACKTICK_NAME = re.compile(r"`[^`\n]*`")
SWIFT_RAW_OPEN = re.compile(r'(#+)("""|")')


def _scan_source(text: str, lang: str) -> Tuple[List[str], List[str], Optional[str]]:
    """Lex `text` as `lang` ("java", "kotlin" or "swift").

    Returns per-line (code, skeleton) with comments removed from both; the skeleton also blanks the contents of
    literals (same length), so braces, quotes and `//` inside them neither count nor truncate the line. Handles Java
    char literals and text blocks; Kotlin char literals, raw strings, `${...}` templates and backtick names (blanked
    but kept between their backticks); Swift `\\(...)` interpolation, `#"..."#` raw strings, nested block comments,
    and `'` as ordinary code (Swift has no char literals). The third value names the first thing the lexer did not
    understand (or None); callers must then treat every tag in the file as unverified.
    """
    text = text.replace("\r", "")
    code: List[str] = []
    skel: List[str] = []
    problem: Optional[str] = None
    nested_comments = lang != "java"
    # Frames: ["code", closer, depth] | ["line"] | ["block", depth] |
    #         ["str", close, multiline, escape, interpolation]   (escape/interpolation may be None)
    stack: List[list] = [["code", None, 0]]
    i, n = 0, len(text)

    def emit(chunk: str, literal: bool) -> None:
        code.append(chunk)
        skel.append("".join(" " if literal and c != "\n" else c for c in chunk) if literal else chunk)

    def push_string(quote: str, hashes: str = "") -> None:
        multiline = quote == '"""'
        if lang == "java":
            escape, interp = "\\", None
        elif lang == "kotlin":
            escape, interp = (None if multiline else "\\"), "kotlin"
        else:
            escape, interp = "\\" + hashes, "swift"
        stack.append(["str", quote + hashes, multiline, escape, interp])

    while i < n:
        frame = stack[-1]
        kind = frame[0]
        ch = text[i]
        if kind == "line":
            if ch == "\n":
                stack.pop()
                emit(ch, False)
            i += 1
        elif kind == "block":
            if text.startswith("*/", i):
                frame[1] -= 1
                if frame[1] == 0:
                    stack.pop()
                i += 2
            elif nested_comments and text.startswith("/*", i):
                frame[1] += 1
                i += 2
            else:
                if ch == "\n":
                    emit(ch, False)
                i += 1
        elif kind == "str":
            _, close, multiline, escape, interp = frame
            if text.startswith(close, i) and not (lang == "kotlin" and multiline and text.startswith('""""', i)):
                emit(close, True)
                stack.pop()
                i += len(close)
            elif ch == "\n" and not multiline:
                problem = problem or "unterminated string literal"
                stack.pop()
                emit(ch, False)
                i += 1
            elif interp == "kotlin" and text.startswith("${", i):
                emit("${", True)
                stack.append(["code", "}", 0])
                i += 2
            elif escape and text.startswith(escape, i):
                j = i + len(escape)
                if interp == "swift" and text.startswith("(", j):
                    emit(text[i:j + 1], True)
                    stack.append(["code", ")", 0])
                    i = j + 1
                elif j < n and (text[j] != "\n" or multiline):
                    emit(text[i:j + 1], True)
                    i = j + 1
                else:
                    emit(text[i:j], True)
                    i = j
            else:
                emit(ch, True)
                i += 1
        else:  # code: top level, or inside a string interpolation (then everything is literal)
            literal = len(stack) > 1
            closer = frame[1]
            raw = SWIFT_RAW_OPEN.match(text, i) if lang == "swift" and ch == "#" else None
            if text.startswith("//", i):
                stack.append(["line"])
                i += 2
            elif text.startswith("/*", i):
                stack.append(["block", 1])
                i += 2
            elif raw:
                emit(raw.group(0), True)
                push_string(raw.group(2), raw.group(1))
                i = raw.end()
            elif text.startswith('"""', i):
                emit('"""', True)
                push_string('"""')
                i += 3
            elif ch == '"':
                emit(ch, True)
                push_string('"')
                i += 1
            elif ch == "'" and lang != "swift":
                char = CHAR_LITERAL.match(text, i)
                if char:
                    emit(char.group(0), True)
                    i = char.end()
                else:
                    problem = problem or "unrecognised character literal"
                    emit(ch, literal)
                    i += 1
            elif ch == "`" and lang != "java":
                name = BACKTICK_NAME.match(text, i)
                if name:
                    emit("`", literal)
                    emit(name.group(0)[1:-1], True)
                    emit("`", literal)
                    i = name.end()
                else:
                    problem = problem or "unterminated backtick name"
                    emit(ch, literal)
                    i += 1
            elif closer and ch == closer and frame[2] == 0:
                stack.pop()
                emit(ch, True)
                i += 1
            else:
                if closer and ch == closer:
                    frame[2] -= 1
                elif closer and ch == {"}": "{", ")": "("}[closer]:
                    frame[2] += 1
                emit(ch, literal)
                i += 1
    if len(stack) > 1 and stack[-1][0] != "line":
        problem = problem or "unterminated comment, string or interpolation at end of file"
    return "".join(code).split("\n"), "".join(skel).split("\n"), problem


def _refs_in_file(path: Path, text: str) -> Dict[str, List[TestRef]]:
    """Tagged tests in one file: tags on non-comment lines, attached to the method (or class) they annotate.

    If the file does not lex cleanly or its braces do not balance, every ref is returned disabled with `problem`
    set: a scanner mistake may hide a tag, but can never make a disabled test count as coverage."""
    found: Dict[str, List[TestRef]] = {}
    code_lines, skel_lines, problem = _scan_source(text, LANGUAGES.get(path.suffix, "java"))
    package = PACKAGE_PATTERN.search("\n".join(skel_lines))
    prefix = package.group(1) + "." if package else ""
    stack: List[list] = []  # [name, disabled, depth the class sits at, body opened]
    depth = 0
    pending = ""  # code, with literals (tags live in strings)
    shape = ""  # same text with literals blanked, for structure (same length as `pending`)
    for line, skel in zip(code_lines, skel_lines):
        pending += line + "\n"
        shape += skel + "\n"
        method = METHOD_PATTERN.search(shape)
        klass = None if method else CLASS_PATTERN.search(shape)
        hit = method or klass
        pushed = None
        if hit:
            annotations = pending[:hit.start()]
            own_disabled = bool(DISABLED_PATTERN.search(annotations))
            if klass:
                pushed = [klass.group(1), own_disabled, depth, False]
                stack.append(pushed)
            names = [entry[0] for entry in stack] or [path.stem]
            cls = prefix + "$".join(names)
            disabled = own_disabled or any(entry[1] for entry in stack)
            keys = {k for pattern in TAG_PATTERNS for k in pattern.findall(annotations)}
            name = None
            if method:
                group = 1 if method.group(1) is not None else 2
                name = pending[method.start(group):method.end(group)]  # backtick names are blanked in `shape`
            for key in keys:
                found.setdefault(key, []).append(TestRef(path=path, cls=cls, method=name, disabled=disabled))
            pending = shape = ""
        elif skel.rstrip().endswith((";", "{", "}")):
            pending = shape = ""
        depth += skel.count("{") - skel.count("}")
        if depth < 0:
            problem = problem or "more closing than opening braces"
        for entry in stack:
            if depth > entry[2] or (entry is pushed and "{" in skel):
                entry[3] = True
        while stack and stack[-1][3] and depth <= stack[-1][2]:
            stack.pop()
    if depth > 0:
        problem = problem or "unclosed braces at end of file"
    if problem:
        for refs in found.values():
            for ref in refs:
                ref.disabled, ref.problem = True, problem
    return found


def tag_locations(root: Path, src_dirs: List[str]) -> Dict[str, List[TestRef]]:
    """Map 'capability/scenario-slug' to the real tests tagged with it (test source sets only)."""
    root = Path(root)
    found: Dict[str, List[TestRef]] = {}
    for src in src_dirs:
        base = root / src
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIPPED_DIRS)
            for filename in sorted(filenames):
                path = Path(dirpath) / filename
                if path.suffix not in TEST_EXTENSIONS:
                    continue
                if not _in_test_source_set(path.relative_to(root).parts):
                    continue
                try:
                    if path.stat().st_size > MAX_SCAN_BYTES:
                        continue
                    text = path.read_bytes().decode("utf-8", errors="ignore")
                except OSError:
                    continue
                for key, refs in _refs_in_file(path, text).items():
                    found.setdefault(key, []).extend(refs)
    return found


def _junit_results(junit: Path, out: _Reporter) -> Optional[Dict[Tuple[str, str], bool]]:
    """(classname, name) -> clean (no failure/error/skipped) for every <testcase> under `junit`."""
    junit = Path(junit)
    if not junit.is_dir():
        out.error(junit, "junit results directory not found")
        return None
    files = sorted(junit.rglob("*.xml"))
    if not files:
        out.error(junit, "no JUnit XML files found; run the tests first")
        return None
    results: Dict[Tuple[str, str], bool] = {}
    for file in files:
        try:
            tree = ElementTree.parse(str(file))
        except (ElementTree.ParseError, OSError) as exc:
            out.error(file, f"cannot read JUnit XML: {exc}")
            return None
        for case in tree.getroot().iter("testcase"):
            clean = not any(child.tag in ("failure", "error", "skipped") for child in case)
            key = (case.get("classname", ""), case.get("name", ""))
            results[key] = results.get(key, True) and clean
    return results


def _passing_run(ref: TestRef, results: Dict[Tuple[str, str], bool]) -> bool:
    matching = [clean for (cls, name), clean in results.items()
                if cls == ref.cls and (ref.method is None or name.startswith(ref.method))]
    return bool(matching) and all(matching)


def _uncovered(key: str, tags: Dict[str, List[TestRef]],
               results: Optional[Dict[Tuple[str, str], bool]]) -> Optional[str]:
    """Why `key` is not covered, or None when a real (enabled, and with `results` passing) test covers it."""
    refs = tags.get(key, [])
    if not refs:
        return f"has no test tagged spec:{key}"
    enabled = [r for r in refs if not r.disabled and not r.problem]
    unparsed = [r for r in refs if r.problem]
    if not enabled and unparsed:
        return (f"is tagged spec:{key} only in test files that could not be parsed reliably "
                f"({unparsed[0].path.name}: {unparsed[0].problem})")
    if not enabled:
        return f"is tagged spec:{key} only on disabled tests"
    if results is not None and not any(_passing_run(r, results) for r in enabled):
        return f"has no passing run in the JUnit results for the test tagged spec:{key}"
    return None


def _changed_scenarios(root: Path, since: str, out: _Reporter) -> List[Tuple[str, Path, Requirement, Scenario]]:
    """Scenarios that are new, whose text differs from `since`, or whose requirement text changed."""
    if _git(root, "rev-parse", "--verify", "--quiet", f"{since}^{{commit}}").returncode != 0:
        out.error(root, f"unknown ref '{since}'")
        return []
    changed = []
    capabilities = root / SPECS_DIR / "capabilities"
    for path in sorted(capabilities.glob("*/spec.md")) if capabilities.is_dir() else []:
        rel = path.relative_to(root).as_posix()
        before = len(out.issues)
        old = _git_show(root, f"{since}:{rel}", path, out)
        if len(out.issues) > before:
            continue
        previous = {}
        bodies = {}
        if old is not None:
            for req in parse_spec(old).requirements:
                bodies[req.name] = req.body
                for scen in req.scenarios:
                    previous[(req.name, scen.name)] = scen.lines
        text = _read(path, out)
        if text is None:
            continue
        for req in parse_spec(text).requirements:
            body_changed = bodies.get(req.name) != req.body
            for scen in req.scenarios:
                if body_changed or previous.get((req.name, scen.name)) != scen.lines:
                    changed.append((path.parent.name, path, req, scen))
    return changed


def coverage(root: Path, change: Optional[str], src_dirs: Optional[List[str]] = None,
             since: Optional[str] = None, junit: Optional[Path] = None) -> List[Issue]:
    root = Path(root)
    out = _Reporter(root)
    targets: List[Tuple[str, Path, Requirement, Scenario]] = []
    if since is not None:
        targets = _changed_scenarios(root, since, out)
        if out.issues:
            return out.issues
    else:
        change_dir = root / SPECS_DIR / "changes" / change
        if change == "archive" or not change_dir.is_dir():
            change_dir = root / SPECS_DIR / "changes" / "archive" / change
        if change == "archive" or not change_dir.is_dir():
            out.error(change_dir, f"no active change '{change}' under {SPECS_DIR / 'changes'} (or its archive)")
            return out.issues
        for capability, path in _delta_files(change_dir):
            text = _read(path, out)
            if text is None:
                continue
            delta = parse_delta(text)
            for req in delta.added + delta.modified:
                targets.extend((capability, path, req, scen) for scen in req.scenarios)
    results = _junit_results(junit, out) if junit is not None else None
    if junit is not None and results is None:
        return out.issues
    tags = tag_locations(root, list(src_dirs or keel_components.source_dirs(root)))
    for capability, path, req, scen in targets:
        reason = _uncovered(f"{capability}/{slug(scen.name)}", tags, results)
        if reason:
            out.error(path, f"scenario '{scen.name}' of '{req.name}' {reason}")
    return out.issues


def _plan_change_name(plan: Path) -> Optional[str]:
    try:
        change, _ = parse_pins(plan.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    return Path(change.rstrip("/")).name if change else None


def _archived_in_range(root: Path, base: str, head: str, out: "_Reporter") -> List[str]:
    """Names of change folders added under changes/archive/ in base..head (never bare files such as .gitkeep)."""
    archive_dir = root / SPECS_DIR / "changes" / "archive"
    rel = archive_dir.relative_to(root).as_posix()
    diff = _git(root, "diff", "--name-only", "-z", "--diff-filter=A", f"{base}..{head}", "--", rel)
    if diff.returncode != 0:
        out.error(archive_dir, f"git diff {base}..{head} failed: {diff.stderr.strip()}")
        return []
    names = set()
    for added in filter(None, diff.stdout.split("\0")):
        parts = Path(added).parts
        if len(parts) > len(Path(rel).parts) + 1:  # a folder component under archive/, not a bare file
            names.add(parts[len(Path(rel).parts)])
    return sorted(names)


def ci(root: Path, base: Optional[str], head: str) -> List[Issue]:
    """Every spec gate CI runs: check, pins of active plans, coverage of active and newly archived changes,
    and (when base is given) the small-change coverage since base. base=None is a first push."""
    root = Path(root)
    out = _Reporter(root)
    if not (root / SPECS_DIR).is_dir():
        out.error(root, f"no {SPECS_DIR}/ found — nothing to gate; run from a Keel project or pass --root")
        return out.issues
    issues: List[Issue] = list(check(root))
    active = [p.name for p in _active_changes(root)]
    plans_dir = root / "docs" / "plans"
    for plan in sorted(plans_dir.glob("*.md")) if plans_dir.is_dir() else []:
        if plan.name != "README.md" and _plan_change_name(plan) in active:
            issues.extend(pins(root, plan))
    names = list(active)
    if base is not None:
        names.extend(n for n in _archived_in_range(root, base, head, out) if n not in names)
    issues.extend(out.issues)
    for name in names:
        issues.extend(coverage(root, name))
    if base is not None:
        issues.extend(coverage(root, None, since=base))
    return issues


# --------------------------------------------------------------------------- CLI


def _report(issues: List[Issue]) -> int:
    for issue in issues:
        print(f"{issue.level.upper()} {issue.path}: {issue.message}")
    failed = any(i.level == "error" for i in issues)
    if not issues:
        print("OK")
    return 1 if failed else 0


def _find_project_root(start: Path) -> Path:
    """The Keel project containing `start` (or the nearest folder with docs/specs); `start` if none."""
    try:
        import keel_scaffold

        found = keel_scaffold.find_root(start)
        if found is not None:
            return found
    except ImportError:
        pass
    for folder in [start.resolve(), *start.resolve().parents]:
        if (folder / SPECS_DIR).is_dir():
            return folder
    return start


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="keel-specs", description=__doc__.splitlines()[0])
    parser.add_argument("--root", help="project root (default: the nearest folder above with docs/specs or .keel)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="validate capability specs, change designs and deltas")
    pins_cmd = sub.add_parser("pins", help="verify a plan's pinned inputs are unchanged since their commits")
    pins_cmd.add_argument("plan", help="plan file, e.g. docs/plans/2026-01-03-cancel-orders.md")
    coverage_cmd = sub.add_parser("coverage", help="check every scenario in a change has a tagged test")
    coverage_cmd.add_argument("change", nargs="?", help="change folder name (omit with --since)")
    coverage_cmd.add_argument("--since", help="small-change lane: cover scenarios added or changed since this git ref")
    coverage_cmd.add_argument("--junit", help="JUnit XML results dir: a scenario is covered only by a passing run")
    coverage_cmd.add_argument("--src", action="append", help="source dir to scan (repeatable; default: the project's component folders)")
    ci_cmd = sub.add_parser("ci", help="run every CI spec gate for the pushed range base..head")
    ci_cmd.add_argument("--base", required=True, help="commit to compare against, or 'none' on a first push")
    ci_cmd.add_argument("--head", required=True, help="commit being checked (usually $GITHUB_SHA)")
    archive_cmd = sub.add_parser("archive", help="fold a change's deltas into capability specs and archive it")
    archive_cmd.add_argument("change", help="change folder name, e.g. 2026-01-02-cancel-orders")
    args = parser.parse_args(argv)
    root = Path(args.root) if args.root else _find_project_root(Path.cwd())
    if args.command == "check" and not (root / SPECS_DIR).is_dir():
        print(f"ERROR {root}: no {SPECS_DIR}/ found — run keel-specs from inside a Keel project or pass --root")
        return 1
    if args.command == "check":
        return _report(check(root))
    if args.command == "pins":
        return _report(pins(root, Path(args.plan)))
    if args.command == "coverage":
        if (args.change is None) == (args.since is None):
            print("ERROR coverage: give exactly one of <change> or --since <ref>")
            return 2
        return _report(coverage(root, args.change, args.src, since=args.since,
                                 junit=Path(args.junit) if args.junit else None))
    if args.command == "ci":
        return _report(ci(root, None if args.base == "none" else args.base, args.head))
    if args.command == "archive":
        try:
            written = archive(root, args.change)
        except ArchiveConflict as conflict:
            for issue in conflict.issues:
                print(f"{issue.level.upper()} {issue.path}: {issue.message}")
            print(f"ERROR archive {args.change}: {conflict}")
            return 1
        print(f"ARCHIVED {args.change}: updated {len(written)} capability spec(s)")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
