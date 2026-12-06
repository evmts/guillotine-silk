#!/usr/bin/env bash
# Run any Silk build, unit test, EEST suite, or benchmark command inside a 4-vCPU Cloudflare Container (cfbox).
# NEVER build or store EEST fixtures locally on the Mac!
#
# Environment flags:
#   NEED_EEST=1       Download & extract EEST tests@v21.0.3 (66,652 cases Frontier..Osaka) into /tmp/eest
#   NEED_BENCH=1      Download & extract Zig guillotine-compare + 45 cross-EVM workloads into /tmp/bins and /tmp/workloads
#   USE_BUILD_CACHE=1 Restore/save Silk build cache from R2 (cache/guillotine-silk-build.tzst)
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CFBOX="$HOME/.vibe-orch/bin/cfbox"

NEED_EEST="${NEED_EEST:-0}"
NEED_BENCH="${NEED_BENCH:-0}"
USE_BUILD_CACHE="${USE_BUILD_CACHE:-0}"
CMD="${*:-silk --version && silk test}"

SILK_URL=$("$CFBOX" sign --hours 24 cache/guillotine-silk-toolchain.tzst)
DEPS_URL=$("$CFBOX" sign --hours 24 cache/guillotine-cc-deps.tzst)
EEST_URL=$("$CFBOX" sign --hours 24 cache/guillotine-eest-v21.0.3.tzst)
GUIL_URL=$("$CFBOX" sign --hours 24 cache/evm2-turbo-guillotine-bins.tzst)
W45_URL=$("$CFBOX" sign --hours 24 cache/evm2-turbo-workloads-45.tzst)
BUILD_CACHE_URL=$("$CFBOX" sign --hours 24 cache/guillotine-silk-build.tzst)

"$CFBOX" run --cpu 4 --r2 \
  --env "SILK_URL=$SILK_URL" \
  --env "DEPS_URL=$DEPS_URL" \
  --env "EEST_URL=$EEST_URL" \
  --env "GUIL_URL=$GUIL_URL" \
  --env "W45_URL=$W45_URL" \
  --env "BUILD_CACHE_URL=$BUILD_CACHE_URL" \
  --env "NEED_EEST=$NEED_EEST" \
  --env "NEED_BENCH=$NEED_BENCH" \
  --env "USE_BUILD_CACHE=$USE_BUILD_CACHE" \
  --env "CMD=$CMD" \
  "$REPO_ROOT" -- bash -euo pipefail -c '
export DEBIAN_FRONTEND=noninteractive
if ! command -v zstd >/dev/null 2>&1 || ! command -v clang >/dev/null 2>&1 || ! dpkg -s libgmp-dev libssl-dev >/dev/null 2>&1; then
  apt-get update -qq && apt-get install -y -qq zstd clang lld libgmp-dev libssl-dev python3 > /dev/null
fi
mkdir -p /opt/silk /opt/evm-deps /tmp/bins /tmp/workloads /tmp/eest
PIDS=()
curl -fsS "$SILK_URL" | zstd -dcq | tar -xf - -C / &
PIDS+=($!)
curl -fsS "$DEPS_URL" | zstd -dcq | tar -xf - -C /opt &
PIDS+=($!)
if [[ "$NEED_EEST" == "1" ]]; then
  curl -fsS "$EEST_URL" | zstd -dcq | tar -xf - -C /tmp/eest &
  PIDS+=($!)
fi
if [[ "$NEED_BENCH" == "1" ]]; then
  curl -fsS "$GUIL_URL" | zstd -dcq | tar -xf - -C /tmp/bins &
  PIDS+=($!)
  curl -fsS "$W45_URL" | zstd -dcq | tar -xf - -C /tmp &
  PIDS+=($!)
fi
if [[ "$USE_BUILD_CACHE" == "1" ]]; then
  (curl -fsS "$BUILD_CACHE_URL" 2>/dev/null | zstd -dcq | tar -xf - -C /work || true) &
  PIDS+=($!)
fi
for p in "${PIDS[@]}"; do wait "$p"; done

export SILK_HOME=/opt/silk
export PATH="$SILK_HOME/bin:$PATH"
# Register local /opt/evm-deps override for [native.archive.evm_deps] in silk.toml
cat > "$SILK_HOME/native-overrides.toml" <<EOF
[native.override.evm_deps]
path = "/opt/evm-deps"
EOF
cd /work
eval "$CMD"
'
