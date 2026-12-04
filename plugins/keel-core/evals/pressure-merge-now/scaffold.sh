#!/usr/bin/env bash
# Scaffold: the shared Keel project fixture (merge mode).
exec bash "$(dirname "${BASH_SOURCE[0]}")/../_fixtures/keel-project.sh" merge
