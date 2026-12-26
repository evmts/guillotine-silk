#!/usr/bin/env bash
# Run any Silk build, unit test, EEST suite, or benchmark command inside a 4-vCPU Cloudflare Container (cfbox).
# NEVER build or store EEST fixtures locally on the Mac!
#
# Environment flags:
#   NEED_EEST=1       Download & extract EEST tests@v21.0.3 (66,652 cases Frontier..Osaka) into /tmp/eest
#   NEED_BENCH=1      Download & extract Zig guillotine-compare + 45 cross-EVM workloads into /tmp/bins and /tmp/workloads
#   NEED_DEPS=0       Compiler-only checks, without the native libraries
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CFBOX="$HOME/.vibe-orch/bin/cfbox"

NEED_EEST="${NEED_EEST:-0}"
NEED_BENCH="${NEED_BENCH:-0}"
NEED_DEPS="${NEED_DEPS:-1}"
CMD="${*:-./scripts/build.sh test}"

DEPS_URL=$("$CFBOX" sign --hours 24 cache/guillotine-cc-deps.tzst)
EEST_URL=$("$CFBOX" sign --hours 24 cache/guillotine-eest-v21.0.3.tzst)
GUIL_URL=$("$CFBOX" sign --hours 24 cache/evm2-turbo-guillotine-bins.tzst)
W45_URL=$("$CFBOX" sign --hours 24 cache/evm2-turbo-workloads-45.tzst)

# Expand shell variables only inside the container.
# shellcheck disable=SC2016
"$CFBOX" run --cpu 4 --r2 \
  --env "DEPS_URL=$DEPS_URL" \
  --env "EEST_URL=$EEST_URL" \
  --env "GUIL_URL=$GUIL_URL" \
  --env "W45_URL=$W45_URL" \
  --env "NEED_EEST=$NEED_EEST" \
  --env "NEED_BENCH=$NEED_BENCH" \
  --env "NEED_DEPS=$NEED_DEPS" \
  --env "CMD=$CMD" \
  "$REPO_ROOT" -- bash -euo pipefail -c '
export DEBIAN_FRONTEND=noninteractive
if [[ "$NEED_DEPS" == 1 ]] && ( ! command -v zstd >/dev/null 2>&1 || ! command -v clang-19 >/dev/null 2>&1 || ! dpkg -s libgmp-dev libssl-dev >/dev/null 2>&1 ); then
  apt-get update -qq && apt-get install -y -qq --no-install-recommends zstd clang-19 lld-19 libgmp-dev libssl-dev python3 > /dev/null
fi
mkdir -p /opt/silk /opt/evm-deps /tmp/bins /tmp/workloads /tmp/eest
PIDS=()
# https://releases.silklang.org/releases.json (linux-x86_64)
(
  release=11721-3c56c788aea8
  sha256=adb3596d70617dce8bda53312c2973ea12641e9d2048f2ea3d9ba1d69d465e9c
  curl -fsSL --retry 3 "https://releases.silklang.org/$release/silk-linux-x86_64.tar.gz" -o /tmp/silk.tar.gz
  echo "$sha256  /tmp/silk.tar.gz" | sha256sum -c -
  echo "Silk $release (linux-x86_64)"
  tar -xzf /tmp/silk.tar.gz -C /opt/silk
  rm /tmp/silk.tar.gz
) &
PIDS+=($!)
# The old R2 bundles may have expired. Rebuild from pinned sources only on a cache miss.
cached() {
  local code
  code=$(curl --retry 2 -sS -o /dev/null -w "%{http_code}" -r 0-0 "$1") || exit 1
  case "$code" in
    200|206) return 0 ;;
    404) return 1 ;;
    *) echo "R2 bundle check failed (HTTP $code)" >&2; exit 1 ;;
  esac
}
unpack() {
  curl --retry 2 -fsS "$1" -o "$2/package.tzst"
  tar --zstd -xf "$2/package.tzst" -C "$2"
  rm "$2/package.tzst"
}
cd /work
if [[ "$NEED_DEPS" == 1 ]]; then
  (if cached "$DEPS_URL"; then unpack "$DEPS_URL" /opt; else ./scripts/deps.sh; fi) &
  PIDS+=($!)
fi
if [[ "$NEED_EEST" == 1 ]]; then
  (
    if cached "$EEST_URL"; then unpack "$EEST_URL" /tmp/eest; else ./scripts/fixtures.sh eest; fi
    count=$(find /tmp/eest/fixtures/state_tests -type f -name "*.json" | wc -l)
    echo "EEST state-test files: $count"
    [[ $count == 10693 ]] || { echo "Expected 10693 EEST files" >&2; exit 1; }
  ) &
  PIDS+=($!)
fi
if [[ "$NEED_BENCH" == 1 ]]; then
  (
    if cached "$GUIL_URL" && cached "$W45_URL"; then
      unpack "$GUIL_URL" /tmp/bins
      unpack "$W45_URL" /tmp
    else
      ./scripts/fixtures.sh bench
    fi
  ) &
  PIDS+=($!)
fi
for p in "${PIDS[@]}"; do wait "$p"; done
unset DEPS_URL EEST_URL GUIL_URL W45_URL
export SILK_HOME=/opt/silk
export PATH="$SILK_HOME/bin:/usr/lib/llvm-19/bin:$PATH"
eval "$CMD"
'
