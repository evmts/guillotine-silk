#!/usr/bin/env bash
# Type-check, run the unit tests and build the release executable in the container.
cd "$(dirname "$0")/.."
./scripts/cf_run.sh 'silk check && silk test --root src/tests.silk 2>&1 | tail -3 && silk build --release 2>&1 | tail -1' 2>&1 | grep -v "^cfbox\|^debconf"
