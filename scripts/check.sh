#!/usr/bin/env bash
# Type-check, run the unit tests and build the release executable in the container.
set -euo pipefail
cd "$(dirname "$0")/.."
./scripts/cf_run.sh './scripts/build.sh test'
