"""Shared plumbing for keel-core hooks: read stdin JSON safely, locate the plugin and the project."""
import json
import os
import sys
from pathlib import Path

PLUGIN_ROOT = Path(os.environ.get("CLAUDE_PLUGIN_ROOT") or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(PLUGIN_ROOT / "lib"))
DATA_DIR = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".claude" / "plugins" / "data" / "keel-core-keel")


def payload() -> dict:
    try:
        data = json.load(sys.stdin)
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def cwd(data: dict) -> Path:
    return Path(data.get("cwd") or os.getcwd())


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj))


def run(main) -> None:
    """Hooks never break a session: any unexpected failure exits 0 with no output."""
    try:
        main()
    except Exception:  # noqa: BLE001 - deliberate: a hook must not crash the session
        pass
    sys.exit(0)
