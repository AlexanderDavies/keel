"""Project workflow preferences. Today: whether each change uses a git worktree or a plain branch.

`.keel/preferences.json` is committed, so the choice reaches new clones. It is also kept in the repository's local
git config, which every worktree shares, so a choice made on an unmerged branch is seen by all checkouts at once.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import keel_scaffold

PREFERENCES_FILE = Path(".keel") / "preferences.json"
ISOLATION_VALUES = ("worktree", "branch")
GIT_KEY = "keel.isolation"
GIT_STAMP_KEY = "keel.isolationUpdated"


def _git_config(root: Path, *args: str) -> Optional[str]:
    try:
        result = subprocess.run(["git", "-C", str(root), "config", "--local", *args],
                                capture_output=True, text=True, check=False)
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _read_file(root: Path) -> dict:
    path = Path(root) / PREFERENCES_FILE
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_bytes().decode("utf-8"))
    except (ValueError, OSError) as error:
        raise keel_scaffold.ScaffoldError(f"{PREFERENCES_FILE} is not valid JSON ({error}); fix it") from None
    if not isinstance(data, dict):
        raise keel_scaffold.ScaffoldError(f"{PREFERENCES_FILE} must be a JSON object")
    return data


def _stamp(text) -> Optional[datetime]:
    try:
        moment = datetime.fromisoformat(str(text))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def get_isolation(root: Path) -> Optional[str]:
    """The project's choice, or None if it hasn't been made. The shared git config holds the latest choice."""
    local = _git_config(Path(root), "--get", GIT_KEY)
    data = _read_file(root)
    file_stamp = _stamp(data.get("updated"))
    if local in ISOLATION_VALUES:
        local_stamp = _stamp(_git_config(Path(root), "--get", GIT_STAMP_KEY))
        # A newer committed choice (say, from a merge or pull) beats an older local one.
        if not (file_stamp and file_stamp > (local_stamp or datetime.min.replace(tzinfo=timezone.utc))):
            return local
    value = data.get("isolation")
    if value is None:
        return None
    if value not in ISOLATION_VALUES:
        raise keel_scaffold.ScaffoldError(f"{PREFERENCES_FILE}: isolation must be one of {', '.join(ISOLATION_VALUES)}")
    return value


def set_isolation(root: Path, value: str) -> Path:
    if value not in ISOLATION_VALUES:
        raise keel_scaffold.ScaffoldError(f"isolation must be one of {', '.join(ISOLATION_VALUES)}, not '{value}'")
    root = Path(root)
    data = _read_file(root)
    data["isolation"] = value
    data["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path = root / PREFERENCES_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _git_config(root, GIT_KEY, value)
    _git_config(root, GIT_STAMP_KEY, data["updated"])
    return path


def _register(sub: "argparse._SubParsersAction") -> None:
    cmd = sub.add_parser("preference", help="read or set a project workflow preference")
    cmd.add_argument("action", choices=("get", "set"))
    cmd.add_argument("key", choices=("isolation",))
    cmd.add_argument("value", nargs="?", help="for isolation: worktree or branch")
    cmd.add_argument("--root", help="project root (default: the Keel project containing the current folder)")


def _run(args: argparse.Namespace) -> int:
    root = keel_scaffold.resolve_root(args.root)
    if args.action == "get":
        print(get_isolation(root) or "unset")
        return 0
    if args.value is None:
        raise keel_scaffold.ScaffoldError("give a value: worktree or branch")
    path = set_isolation(root, args.value)
    print(f"SET isolation = {args.value} ({path}; commit it with this change)")
    return 0


keel_scaffold.extra_command("preference", _register, _run)
