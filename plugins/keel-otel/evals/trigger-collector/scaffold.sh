#!/usr/bin/env bash
# Scaffold: keel-otel's orders project with obs wired (health mode).
exec bash "$(dirname "${BASH_SOURCE[0]}")/../_fixtures/obs-project.sh" health
