#!/usr/bin/env bash
# Scaffold: keel-otel's orders project with obs wired (billing mode).
exec bash "$(dirname "${BASH_SOURCE[0]}")/../_fixtures/obs-project.sh" billing
