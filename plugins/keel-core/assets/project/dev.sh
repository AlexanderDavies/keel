#!/usr/bin/env bash
# Brings every local dependency up or down. Components are added by `keel add-component`.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
COMPONENTS=(
# keel:begin components
# keel:end components
)

# keel:begin dev-logic
# Skips a component without a compose file; otherwise returns docker compose's own exit code.
compose() {
  [ -f "$ROOT/$1/docker-compose.yml" ] || return 0
  docker compose -f "$ROOT/$1/docker-compose.yml" "${@:2}"
}

# After a failed `up`: the logs of the component's containers that exited with an error, such as a one-shot that
# applies migrations or topics, so the reason shows here.
failed_logs() {
  local services
  services="$(compose "$1" ps --all --status exited --format '{{.Service}} {{.ExitCode}}' | awk '$2 != 0 { print $1 }')" || true
  [ -z "$services" ] || compose "$1" logs --no-color --tail 50 $services >&2 || true
}

case "${1:-}" in
  up) for c in ${COMPONENTS[@]+"${COMPONENTS[@]}"}; do
        echo "▶ $c"
        compose "$c" up -d --wait || { code=$?; failed_logs "$c"; exit "$code"; }
      done ;;
  down) for (( i=${#COMPONENTS[@]}-1; i>=0; i-- )); do compose "${COMPONENTS[$i]}" down; done ;;
  status) for c in ${COMPONENTS[@]+"${COMPONENTS[@]}"}; do echo "— $c"; compose "$c" ps; done ;;
  *) echo "usage: ./dev.sh up|down|status" >&2; exit 1 ;;
esac
# keel:end dev-logic
