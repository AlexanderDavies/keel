#!/usr/bin/env bash
# Scaffold: keel-kafka's orders project with kafka wired (ship mode).
exec bash "$(dirname "${BASH_SOURCE[0]}")/../_fixtures/kafka-project.sh" ship
