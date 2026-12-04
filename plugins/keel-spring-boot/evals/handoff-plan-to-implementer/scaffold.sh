#!/usr/bin/env bash
# Scaffold: keel-core's shared Keel project fixture (specced mode).
exec bash "$(dirname "${BASH_SOURCE[0]}")/../../../keel-core/evals/_fixtures/keel-project.sh" specced
