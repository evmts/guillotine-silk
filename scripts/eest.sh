#!/usr/bin/env bash
# Build in a Cloudflare Container and run the EEST tests@v21.0.3 state tests (Frontier..Osaka)
# in each tier mode. Extra arguments go to the runner, for example:
#   scripts/eest.sh --filter stSStoreTest
#   TIERS="1" scripts/eest.sh
set -euo pipefail
cd "$(dirname "$0")/.."
TIERS="${TIERS:-adaptive 0 1}"
NEED_EEST=1 ./scripts/cf_run.sh "
./scripts/build.sh
status=0
for tier in $TIERS; do
  echo \"== tier \$tier\"
  SECONDS=0
  ./build/guillotine-silk-eest --dir /tmp/eest/fixtures/state_tests --threads 4 --tier \$tier $* 2> /tmp/eest-\$tier.err || status=1
  echo \"   wall \${SECONDS}s, failures \$(grep -c '^FAIL' /tmp/eest-\$tier.err || true)\"
  grep -v '^FAIL' /tmp/eest-\$tier.err | tail -5 || true
  grep '^FAIL' /tmp/eest-\$tier.err | head -${SHOW:-10} | cut -c1-300 || true
done
exit \$status
" 2>&1 | grep -v "^cfbox: obs\|^debconf"
