#!/usr/bin/env bash
# Scaffold: keel-keycloak's orders project with iam wired to api (webapp mode).
exec bash "$(dirname "${BASH_SOURCE[0]}")/../_fixtures/iam-project.sh" webapp
