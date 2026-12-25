#!/usr/bin/env bash
# Build in a Cloudflare Container and compare all 45 workloads, cold and warm, with the Zig
# reference runner. Columns: mode, workload, zig gas, silk gas, zig median ns, silk median ns,
# baseline median ns, verdict.
#   SAMPLES=9 WARMUP=3 scripts/bench.sh
#   scripts/bench.sh warm
#   BASELINE_REF=<commit> scripts/bench.sh   # also build and time a compatible earlier commit
set -euo pipefail
cd "$(dirname "$0")/.."
NEED_BENCH=1 ./scripts/cf_run.sh "
./scripts/build.sh
if [ -n '${BASELINE_REF:-}' ]; then
  mkdir -p /tmp/base
  curl -fsSL https://github.com/evmts/guillotine-silk/archive/${BASELINE_REF:-}.tar.gz | tar -xz -C /tmp/base --strip-components=1
  (cd /tmp/base && ./scripts/build.sh)
  export BASELINE=/tmp/base/build/guillotine-silk-bench
fi
SAMPLES=${SAMPLES:-5} WARMUP=${WARMUP:-2} python3 scripts/compare.py $*
" 2>&1 | grep -v "^cfbox: obs\|^debconf\|^tar:"
