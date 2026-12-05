#!/usr/bin/env bash
# Scaffold: keel-core's shared Keel project fixture (planned mode), with the Spring Boot component in api/.
exec bash "$(dirname "${BASH_SOURCE[0]}")/../../../keel-core/evals/_fixtures/keel-project.sh" planned api
