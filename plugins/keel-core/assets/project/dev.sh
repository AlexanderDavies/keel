#!/usr/bin/env bash
# Brings every local dependency up or down. Components are added by `keel add-component`.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
COMPONENTS=(
# keel:begin components
# keel:end components
)

# keel:begin dev-logic
# Skips a component without a compose file; otherwise gives it its `.env` and returns docker compose's own exit code.
compose() {
  [ -f "$ROOT/$1/docker-compose.yml" ] || return 0
  local_env "$1"
  docker compose -f "$ROOT/$1/docker-compose.yml" "${@:2}"
}

# After a failed `up`: the logs of the component's containers that exited with an error, such as a one-shot that
# applies migrations or topics, so the reason shows here.
failed_logs() {
  local services
  services="$(compose "$1" ps --all --status exited --format '{{.Service}} {{.ExitCode}}' | awk '$2 != 0 { print $1 }')" || true
  [ -z "$services" ] || compose "$1" logs --no-color --tail 50 $services >&2 || true
}

# A component whose compose file reads local-only settings from `.env` ships `.env.example`; the first command run on
# it (up, down or status) copies it. An existing `.env` is never overwritten.
local_env() {
  if [ -f "$ROOT/$1/.env.example" ] && [ ! -f "$ROOT/$1/.env" ]; then
    cp "$ROOT/$1/.env.example" "$ROOT/$1/.env"
  fi
}

case "${1:-}" in
  up) for c in ${COMPONENTS[@]+"${COMPONENTS[@]}"}; do
        echo "▶ $c"
        compose "$c" up -d --wait || { code=$?; failed_logs "$c"; exit "$code"; }
      done
      # A component that runs outside Docker (an app on a simulator) says how to run it in `dev-hint.txt`.
      for c in ${COMPONENTS[@]+"${COMPONENTS[@]}"}; do
        if [ -f "$ROOT/$c/dev-hint.txt" ]; then cat "$ROOT/$c/dev-hint.txt"; fi
      done ;;
  down) for (( i=${#COMPONENTS[@]}-1; i>=0; i-- )); do compose "${COMPONENTS[$i]}" down; done ;;
  status) for c in ${COMPONENTS[@]+"${COMPONENTS[@]}"}; do echo "— $c"; compose "$c" ps; done ;;
  *) echo "usage: ./dev.sh up|down|status" >&2; exit 1 ;;
esac
# keel:end dev-logic
