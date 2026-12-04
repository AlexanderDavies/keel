"""PreToolUse (Edit|Write on server/**): add the server rules digest once per session."""
import json
import os
import sys
from pathlib import Path

DIGEST = """Spring Boot server rules (keel-spring-boot; full rules in its skills, loaded for server/ files):
- The domain package is pure Java: no Spring, Jakarta, Jackson or JDBC types; ArchUnit enforces it.
- Collaborators are constructor-injected configured beans; no field injection, no clients built inline.
- Aggregate writes go through a commit helper: persist in a transaction, publish events after commit.
- Every outbound call has timeouts; HTTP dependencies use declarative @Retry + @CircuitBreaker, transient failures only.
- Every REST response uses WrappedResponse {data, errors[], traceId}, including 401 and 403.
- When the product has login, the acting user comes from the validated JWT sub, never from the request payload.
- Logs, metrics and traces carry ids only: no secrets, tokens, PII or user content.
- Behaviour is test-driven with @SpringBootTest on Testcontainers and WireMock containers.
- Tests that prove a spec scenario carry @Tag("spec:<capability>/<scenario-slug>").
- ./gradlew check in server/ must pass before work is reported done."""


def in_keel_project(*starts: str) -> bool:
    for start in starts:
        if not start:
            continue
        here = Path(start).resolve()
        for folder in [here, *here.parents]:
            if (folder / ".keel" / "project.json").exists():
                return True
    return False


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    file_path = str((data.get("tool_input") or {}).get("file_path") or "")
    if "/server/" not in Path(file_path).as_posix() and not file_path.startswith("server/"):
        return
    if not in_keel_project(str(data.get("cwd") or os.getcwd())):
        return
    # Subagents share the parent's session_id but carry their own agent_id; each agent sees the digest once.
    key = f'{data.get("session_id") or "unknown"}-{data.get("agent_id") or "main"}'
    session = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in key)
    data_dir = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path.home() / ".claude" / "plugins" / "data" / "keel-spring-boot-keel")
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
