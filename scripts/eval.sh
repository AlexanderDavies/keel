#!/usr/bin/env bash
# Runs a plugin's eval suite (`claude plugin eval`) with the plugins it depends on in place.
#
# An eval run loads only the plugins its case lists, from inside the plugin under test, so this copies them into the
# git-ignored `plugins/<plugin>/.eval-deps/` first: Superpowers (from your installed copy, >=7.0.0 <8.0.0) into each
# plugin, keel-core into keel-spring-boot, keel-postgres and keel-otel, keel-spring-boot into keel-postgres (its
# fixture wires a Spring Boot server to the database), keel-spring-boot and keel-postgres into keel-otel (its
# fixture adds obs to that project), and keel-core, keel-spring-boot, keel-otel and keel-postgres into keel-kafka (its
# fixture adds kafka to keel-otel's project), and keel-core, keel-spring-boot and keel-otel into keel-keycloak (its
# fixture wires a Spring Boot server to iam), and keel-core, keel-spring-boot and keel-keycloak into keel-ios (its
# cases run with the plugins a project with a server and iam would have). Cases scaffold their project with `--scaffold` and run commands with
# Bash, Write and Edit, so this passes those too.
#
# Usage: scripts/eval.sh plugins/keel-core [more `claude plugin eval` options, e.g. --case <name> --runs 1 -j 3]
# Extra options pass straight through: add --no-publish to keep the HTML report local instead of publishing it to
# claude.ai as a private artifact.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
target=${1:?usage: scripts/eval.sh plugins/<plugin> [claude plugin eval options]}
shift
superpowers=${KEEL_SUPERPOWERS_DIR:-$(python3 - "$HOME/.claude/plugins/cache/claude-plugins-official/superpowers" <<'PY'
import sys
from pathlib import Path
found = []
for d in Path(sys.argv[1]).glob("7.*"):
    try:
        found.append((tuple(int(p) for p in d.name.split(".")), d))
    except ValueError:
        pass
print(max(found)[1] if found else "")
PY
)}
if [ -z "$superpowers" ] || [ ! -f "$superpowers/.claude-plugin/plugin.json" ]; then
  echo "Superpowers 7.x not found; install it or set KEEL_SUPERPOWERS_DIR to its plugin folder" >&2
  exit 1
fi
copy() {
  rm -rf "$2"
  mkdir -p "$2"
  rsync -a --exclude .git --exclude evals --exclude .eval-deps --exclude __pycache__ "$1/" "$2/"
}
copy "$superpowers" "$root/plugins/keel-core/.eval-deps/superpowers"
copy "$superpowers" "$root/plugins/keel-spring-boot/.eval-deps/superpowers"
copy "$root/plugins/keel-core" "$root/plugins/keel-spring-boot/.eval-deps/keel-core"
copy "$superpowers" "$root/plugins/keel-postgres/.eval-deps/superpowers"
copy "$root/plugins/keel-core" "$root/plugins/keel-postgres/.eval-deps/keel-core"
copy "$root/plugins/keel-spring-boot" "$root/plugins/keel-postgres/.eval-deps/keel-spring-boot"
copy "$superpowers" "$root/plugins/keel-otel/.eval-deps/superpowers"
copy "$root/plugins/keel-core" "$root/plugins/keel-otel/.eval-deps/keel-core"
copy "$root/plugins/keel-spring-boot" "$root/plugins/keel-otel/.eval-deps/keel-spring-boot"
copy "$root/plugins/keel-postgres" "$root/plugins/keel-otel/.eval-deps/keel-postgres"
copy "$superpowers" "$root/plugins/keel-kafka/.eval-deps/superpowers"
copy "$root/plugins/keel-core" "$root/plugins/keel-kafka/.eval-deps/keel-core"
copy "$root/plugins/keel-spring-boot" "$root/plugins/keel-kafka/.eval-deps/keel-spring-boot"
copy "$root/plugins/keel-otel" "$root/plugins/keel-kafka/.eval-deps/keel-otel"
copy "$root/plugins/keel-postgres" "$root/plugins/keel-kafka/.eval-deps/keel-postgres"
copy "$superpowers" "$root/plugins/keel-keycloak/.eval-deps/superpowers"
copy "$root/plugins/keel-core" "$root/plugins/keel-keycloak/.eval-deps/keel-core"
copy "$root/plugins/keel-spring-boot" "$root/plugins/keel-keycloak/.eval-deps/keel-spring-boot"
copy "$root/plugins/keel-otel" "$root/plugins/keel-keycloak/.eval-deps/keel-otel"
copy "$superpowers" "$root/plugins/keel-ios/.eval-deps/superpowers"
copy "$root/plugins/keel-core" "$root/plugins/keel-ios/.eval-deps/keel-core"
copy "$root/plugins/keel-spring-boot" "$root/plugins/keel-ios/.eval-deps/keel-spring-boot"
copy "$root/plugins/keel-keycloak" "$root/plugins/keel-ios/.eval-deps/keel-keycloak"
exec claude plugin eval "$target" --scaffold --allow-tools Bash Write Edit "$@"
