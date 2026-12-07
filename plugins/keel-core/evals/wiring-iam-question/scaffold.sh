#!/usr/bin/env bash
# Scaffold: the shared Keel project fixture (iam-added mode), with the Spring Boot component in api/.
exec bash "$(dirname "${BASH_SOURCE[0]}")/../_fixtures/keel-project.sh" iam-added api
