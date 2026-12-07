#!/usr/bin/env bash
# Scaffold: keel-keycloak's orders project with iam wired to api (mine mode).
exec bash "$(dirname "${BASH_SOURCE[0]}")/../_fixtures/iam-project.sh" mine
