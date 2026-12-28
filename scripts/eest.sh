#!/usr/bin/env bash
# Build in a Cloudflare Container and run the EEST tests@v21.0.3 state tests (Frontier..Osaka)
# in each tier mode. Optional arguments are --threads N and --filter TEXT.
#   scripts/eest.sh --filter stSStoreTest
#   TIERS="1" scripts/eest.sh
set -euo pipefail
cd "$(dirname "$0")/.."
TIERS="${TIERS:-adaptive 0 1}"
read -ra tiers <<< "$TIERS"
(( ${#tiers[@]} )) || exit 2
for tier in "${tiers[@]}"; do
  case "$tier" in adaptive|0|1) ;; *) echo "Invalid tier: $tier" >&2; exit 2 ;; esac
done
[[ ${SHOW:-10} =~ ^[0-9]+$ ]] || exit 2
threads=4
filter=
while (( $# )); do
  (( $# >= 2 )) || { echo "Missing value for $1" >&2; exit 2; }
  case "$1" in
    --threads) threads=$2 ;;
    --filter) filter=$2 ;;
    *) echo "Expected --filter or --threads. Select tiers with TIERS." >&2; exit 2 ;;
  esac
  shift 2
done
# cf_run evaluates a single command in Bash. Quote each argument across that boundary.
args=(--threads "$threads")
if [[ -n $filter ]]; then
  args+=(--filter "$filter")
else
  args+=(--expected-cases 66652)
fi
printf -v quoted ' %q' "${args[@]}"
NEED_EEST=1 ./scripts/cf_run.sh "
./scripts/build.sh
status=0
for tier in ${tiers[*]}; do
  echo \"== tier \$tier\"
  SECONDS=0
  ./build/guillotine-silk-eest --dir /tmp/eest/fixtures/state_tests --tier \$tier $quoted 2> /tmp/eest-\$tier.err || status=1
  echo \"   wall \${SECONDS}s, failures \$(grep -c '^FAIL' /tmp/eest-\$tier.err || true)\"
  grep -v '^FAIL' /tmp/eest-\$tier.err | tail -5 || true
  grep '^FAIL' /tmp/eest-\$tier.err | head -${SHOW:-10} | cut -c1-300 || true
done
exit \$status
" 2>&1 | grep -v "^cfbox: obs\|^debconf"
