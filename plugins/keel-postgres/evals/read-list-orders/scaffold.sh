#!/usr/bin/env bash
# Scaffold: keel-postgres's wired orders project (history mode).
exec bash "$(dirname "${BASH_SOURCE[0]}")/../_fixtures/orders-db-project.sh" history
