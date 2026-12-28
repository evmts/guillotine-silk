#!/usr/bin/env bash
# usage: demo.sh OUT_DIR WORKLOAD_DIR   A masked bug: same gas, same output, wrong instruction.
set -u
w=$2/factorial.json
echo '1. Two correct tiers agree:'
"$1/flight" --workload "$w"
echo '2. Execution 500 of one fused Tier 1 multiply returns one wrong bit. "outcome":"same" means'
echo '   that comparing status, gas and output cannot see it. The recorder names the offset:'
"$1/flight" --workload "$w" --fault-kind 1 --fault-handler 138 --fault-nth 500
exit 0
