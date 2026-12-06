#!/usr/bin/env bash
# Scaffold: the shared Keel project fixture (obs-added mode), with the Spring Boot component in api/.
exec bash "$(dirname "${BASH_SOURCE[0]}")/../_fixtures/keel-project.sh" obs-added api
