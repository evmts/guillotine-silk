#!/usr/bin/env bash
# Run INSIDE the container (through scripts/cf_run.sh): build the release executable and publish
# it under the two tool names. Both names run the same program; the arguments select the tool.
set -euo pipefail
silk build --release 2>&1 | tail -1
BIN=build/x86_64-unknown-linux-gnu/release/guillotine-silk
ln -f "$BIN" build/guillotine-silk-eest
ln -f "$BIN" build/guillotine-silk-bench
