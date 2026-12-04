"""Session memory for Keel projects: checkpoints in .keel/memory/, restore text, and an edit counter."""
from __future__ import annotations

import argparse
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import keel_scaffold

MEMORY_DIR = Path(".keel") / "memory"
CURRENT = "current.md"  # legacy single snapshot (pre-0.1.0 projects)
START_HINT = "/keel-core:product-design"
SNAPSHOTS = "current"  # per-branch snapshots: .keel/memory/current/<branch-slug>.md
CONFLICT_MARKERS = ("<<<<<<<", "=======", ">>>>>>>")
REMINDER_THRESHOLD = 15
FIELDS = (("phase", "Phase"), ("change", "Active change"), ("branch", "Branch"), ("step", "Current step"),
          ("last", "Last completed"), ("next", "Next step"), ("questions", "Open questions"),
          ("decisions", "Pending decisions"), ("ledger", "Execution ledger"))


def _one_line(value: str) -> str:
    """Collapse any line breaks so a value can never start a forged `- **Label:**` line."""
    return " ".join(value.split())


def snapshot_path(root: Path, branch: Optional[str]) -> Path:
    slug = keel_scaffold.branch_slug(branch) if branch else "detached"
    return Path(root) / MEMORY_DIR / SNAPSHOTS / f"{slug}.md"


def handoff_path(root: Path, target: str, source: Optional[str]) -> Path:
    """A finished branch's note for `target` (e.g. the default branch): `<target-slug>@<source-slug>.md`.
    One file per source branch, so two branches landing never conflict; `@` never appears in a slug."""
    source_slug = keel_scaffold.branch_slug(source) if source else "detached"
    return Path(root) / MEMORY_DIR / SNAPSHOTS / f"{keel_scaffold.branch_slug(target)}@{source_slug}.md"


def _handoffs(root: Path, target: Optional[str]) -> List[Path]:
    if not target:
        return []
    folder = Path(root) / MEMORY_DIR / SNAPSHOTS
    return sorted(folder.glob(f"{keel_scaffold.branch_slug(target)}@*.md")) if folder.is_dir() else []


def _updated(path: Path) -> str:
    try:
        return _field(_readable(path), "Updated")
    except OSError:
        return ""


def write_checkpoint(root: Path, snapshot: Dict[str, str], note: str, now: datetime,
                     branch: Optional[str] = None) -> Tuple[Path, Path]:
    """Write the snapshot for `branch` (default: the current branch) and append `note` to today's log."""
    directory = Path(root) / MEMORY_DIR
    directory.mkdir(parents=True, exist_ok=True)
    lines = ["# Current state", "", f"- **Updated:** {now.strftime('%Y-%m-%dT%H:%M')}"]
    lines += [f"- **{label}:** {_one_line(snapshot[key])}" for key, label in FIELDS if (snapshot.get(key) or "").strip()]
    here = keel_scaffold.current_branch(root)
    if branch:  # a hand-off for another branch: replace older hand-offs to it
        current = handoff_path(root, branch, here)
        for older in _handoffs(root, branch):
            if older != current:
                older.unlink()
    else:
        current = snapshot_path(root, here)
    current.parent.mkdir(parents=True, exist_ok=True)
    current.write_text("\n".join(lines) + "\n", encoding="utf-8")

    phase = _one_line(snapshot.get("phase") or "") or "checkpoint"
    return current, append_log(root, phase, note, now)


def append_log(root: Path, heading: str, body: str, now: datetime) -> Path:
    """Append a `## HH:MM — heading` entry to today's daily log, .keel/memory/YYYY-MM-DD.md."""
    directory = Path(root) / MEMORY_DIR
    directory.mkdir(parents=True, exist_ok=True)
    log = directory / f"{now.strftime('%Y-%m-%d')}.md"
    header = "" if log.exists() else f"# {now.strftime('%Y-%m-%d')}\n"
    with log.open("a", encoding="utf-8") as handle:
        handle.write(f"{header}\n## {now.strftime('%H:%M')} — {heading}\n\n{body.strip()}\n")
    return log


def _own_snapshot(root: Path) -> Optional[Path]:
    """The newest of this branch's snapshot and the hand-offs finished branches left for it, or the legacy single
    `current.md` when there is neither."""
    branch = keel_scaffold.current_branch(root)
    path = snapshot_path(root, branch)
    candidates = ([path] if path.exists() else []) + _handoffs(root, branch)
    if candidates:
        return max(candidates, key=_updated)
    legacy = Path(root) / MEMORY_DIR / CURRENT
    return legacy if legacy.exists() else None


def _product_unfilled(root: Path) -> bool:
    """True when docs/specs/product.md is absent or its `## Summary` section is still only the template comment."""
    try:
        text = (root / "docs" / "specs" / "product.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return True
    match = re.search(r"^## Summary[ \t]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    body = re.sub(r"<!--.*?-->", "", match.group(1) if match else "", flags=re.S)
    return not body.strip()


def _clean(text: str, label: str) -> str:
    if any(line.startswith(CONFLICT_MARKERS) for line in text.splitlines()):
        return f"(snapshot has unresolved merge conflicts: {label})"
    return text


def read_memory(root: Path, entries: int = 3) -> str:
    """This branch's snapshot, the last `entries` entries of the newest daily log, then other active work."""
    try:
        directory = Path(root) / MEMORY_DIR
        if not directory.is_dir():
            return ""
        parts = []
        own = _own_snapshot(root)
        if own is not None:
            parts.append(_clean(_readable(own), str(own.relative_to(Path(root)))))
        elif _product_unfilled(Path(root)):
            parts.append(f"No snapshot yet — start with {START_HINT}")
        logs = sorted(p for p in directory.glob("[0-9]*.md"))
        if logs:
            sections = _readable(logs[-1]).split("\n## ")
            recent = ["## " + s.strip() for s in sections[1:]][-entries:]
            if recent:
                parts.append(f"Recent log ({logs[-1].stem}):\n\n" + "\n\n".join(recent))
        others = _other_work(Path(root))
        if others:
            parts.append("Other active work:\n" + "\n".join(f"- {line}" for line in others))
        return "\n\n".join(p for p in parts if p.strip())
    except OSError:
        return ""


def _field(text: str, label: str) -> str:
    prefix = f"- **{label}:**"
    for line in text.splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return ""


def _summary(branch: str, text: str, label: str) -> str:
    text = _clean(text, label)
    if text.startswith("(snapshot has unresolved"):
        return f"{branch}: {text}"
    return f"{branch}: {_field(text, 'Phase') or '?'} · {_field(text, 'Next step') or '?'}"


def _other_work(root: Path) -> List[str]:
    """One line per snapshot on other worktrees (their files) and other local branches (committed copies)."""
    mine = keel_scaffold.current_branch(root)
    top = keel_scaffold.git(root, "rev-parse", "--show-toplevel")
    if top is None:
        return []
    try:
        relative = root.resolve().relative_to(Path(top.strip()).resolve())
    except ValueError:
        relative = Path(".")
    lines: List[str] = []
    seen = {mine} if mine else set()
    here = root.resolve()
    for path, branch in keel_scaffold.worktrees(root):
        if path is None or branch is None or branch in seen:
            continue
        seen.add(branch)
        file = snapshot_path(path / relative, branch)
        try:
            if (path / relative).resolve() != here and file.exists():
                lines.append(_summary(branch, _readable(file), f"{branch} worktree"))
        except OSError:
            continue
    refs = keel_scaffold.git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads") or ""
    for branch in refs.splitlines():
        if not branch or branch in seen:
            continue
        seen.add(branch)
        spec = f"{branch}:{(relative / MEMORY_DIR / SNAPSHOTS / (keel_scaffold.branch_slug(branch) + '.md')).as_posix()}"
        text = keel_scaffold.git(root, "show", spec)
        if text is not None and text.strip():
            lines.append(_summary(branch, "".join(c for c in text if c in "\n\t" or c >= " ").strip(), branch))
    return lines


def _readable(path: Path) -> str:
    text = path.read_bytes().decode("utf-8", errors="replace")
    return "".join(ch for ch in text if ch == "\n" or ch == "\t" or ch >= " ").strip()


def _edits_file(data_dir: Path, session_id: str) -> Path:
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in session_id) or "unknown"
    return Path(data_dir) / "edits" / safe


def record_edit(data_dir: Path, session_id: str, now: float) -> None:
    path = _edits_file(data_dir, session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"{now}\n")


def mark_reminded(data_dir: Path, session_id: str, now: float) -> None:
    path = _edits_file(data_dir, session_id).with_suffix(".reminded")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{now}\n", encoding="utf-8")


def edits_since_checkpoint(root: Path, data_dir: Path, session_id: str) -> int:
    current = _own_snapshot(root)
    cutoff = current.stat().st_mtime if current is not None else 0.0
    reminded = _edits_file(data_dir, session_id).with_suffix(".reminded")
    if reminded.exists():
        try:
            if float(reminded.read_text().strip() or 0) > cutoff:
                return 0  # already reminded since the last checkpoint; stay quiet until it is rewritten
        except ValueError:
            pass
    edits = _edits_file(data_dir, session_id)
    if not edits.exists():
        return 0
    count = 0
    for line in edits.read_text().splitlines():
        try:
            if float(line) > cutoff:
                count += 1
        except ValueError:
            continue
    return count


def _register(sub: "argparse._SubParsersAction") -> None:
    cmd = sub.add_parser("checkpoint", help="record the current workflow state in .keel/memory")
    cmd.add_argument("--phase", required=True, help="product design · feature · small change · ad hoc")
    for key, label in FIELDS[1:]:
        cmd.add_argument(f"--{key}", default="", help=label)
    cmd.add_argument("--note", required=True, help="what happened, decisions and why, what's next")
    cmd.add_argument("--for-branch", help="write this branch's snapshot instead of the current one's (e.g. the "
                                          "default branch's next step, written before the merge so it lands with it)")
    cmd.add_argument("--root", help="project root (default: the Keel project containing the current folder)")


def _run(args: argparse.Namespace) -> int:
    snapshot = {key: getattr(args, key) for key, _ in FIELDS}
    current, log = write_checkpoint(keel_scaffold.resolve_root(args.root), snapshot, args.note, datetime.now(),
                                    branch=args.for_branch)
    print(f"CHECKPOINT {current} · {log}")
    return 0


keel_scaffold.extra_command("checkpoint", _register, _run)
