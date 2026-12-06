# Benchmarks

All numbers come from one Cloudflare Container (4 vCPU, x86-64, `silk v0.1.0-dev.119`), job
`a273d8b509d2e9f3a2f4700b`. Nothing was built or timed on a developer machine.

## Method

`scripts/bench.sh` builds the release executable, builds the **before** executable from commit
`0bddd29` (Milestone 3: the first version with exact parity, before any optimization), and runs
`scripts/compare.py`. For each of the 45 workloads and each mode, the script runs three runners
in turn in the same container:

1. Zig `guillotine-compare` (`--engine guillotine`), the reference.
2. The before build of `guillotine-silk-bench`.
3. The current build of `guillotine-silk-bench`.

Each run takes 3 warm-up iterations and 15 samples and reports the median. A row passes when
`success`, `gas_used` and `output_hex` are identical across all three. The timed region is the
transaction call; loading the workload and building the world are outside it.

```sh
BASELINE_REF=0bddd2995b3220d278feeb7d3a30c150c8dc4ee1 SAMPLES=15 WARMUP=3 ./scripts/bench.sh
```

Cloudflare vCPUs are shared, and run-to-run medians of the sub-10 µs workloads move by tens of
percent. Compare the three columns of one row, which ran seconds apart, and treat ratios near 1.0
as ties.

## Result

- **Parity:** 90 rows, 0 mismatches.
- **Against Zig:** the median Silk/Zig time ratio is **1.12 cold** (geometric mean 1.00) and
  **1.24 warm** (geometric mean 1.04). Silk is faster than Zig on 19 of 45 cold rows and
  14 of 45 warm rows.
- **Against the before build:** the median speedup is **1.29x cold** (geometric mean 1.74x) and
  **1.16x warm** (geometric mean 1.18x).

The Zig runner is the stronger engine on tight arithmetic loops (`factorial`, `fibonacci`,
`loop_arithmetic`), where it runs 1.5 to 3.3 times faster. Silk is ahead on call-heavy and
dispatch-light workloads (`deep_call_revert`, `cold_large_contract`, `counter`, the proxies).

Median microseconds per transaction:

| Workload | Gas | Zig cold | Silk cold | Before cold | Zig warm | Silk warm | Before warm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `aggregation_router_v6` | 321,324 | 249 | 226 | 821 | 127 | 167 | 177 |
| `airdrop` | 23,435 | 0.95 | 0.68 | 0.73 | 0.50 | 0.21 | 0.27 |
| `balancer_vault` | 77,348 | 61.7 | 59.5 | 213 | 31.3 | 32.6 | 25.5 |
| `bswap64` | 21,986 | 1.50 | 0.80 | 1.77 | 0.97 | 0.59 | 0.53 |
| `bswap64_opt` | 21,836 | 1.01 | 1.24 | 1.56 | 0.62 | 0.52 | 0.57 |
| `burntpix` | 92,399,448 | 22,011 | 27,532 | 35,728 | 19,493 | 28,926 | 34,630 |
| `cold_large_contract` | 21,036 | 0.45 | 0.11 | 0.13 | 0.33 | 0.08 | 0.09 |
| `counter` | 43,363 | 0.86 | 0.33 | 0.89 | 0.65 | 0.21 | 0.23 |
| `curve_3pool` | 55,057 | 12.0 | 30.0 | 74.1 | 8.38 | 17.0 | 16.4 |
| `curve_stableswap` | 157,780 | 35.9 | 84.2 | 73.1 | 36.5 | 55.6 | 61.1 |
| `curve_tricrypto2` | 100,307 | 62.1 | 80.3 | 185 | 19.4 | 40.4 | 40.4 |
| `deep_call_revert` | 745,513 | 112 | 5.66 | 6.21 | 11.3 | 4.90 | 8.54 |
| `entry_point_v0_7` | 251,245 | 172 | 174 | 470 | 138 | 157 | 225 |
| `erc20_transfer` | 13,529,850 | 7,122 | 6,370 | 8,107 | 5,130 | 6,227 | 7,930 |
| `factorial` | 87,203 | 8.83 | 28.3 | 51.2 | 8.36 | 27.9 | 39.4 |
| `fiat_token` | 23,445 | 0.78 | 0.54 | 0.58 | 0.49 | 0.26 | 0.51 |
| `fibonacci` | 84,203 | 17.5 | 26.5 | 36.1 | 9.67 | 25.1 | 49.6 |
| `hash_10k` | 2,572,907 | 3,005 | 4,023 | 5,188 | 3,211 | 4,298 | 5,181 |
| `loop_arithmetic` | 154,141 | 51.2 | 125 | 204 | 55.3 | 121 | 218 |
| `loop_create2_deploy` | 1,103,743 | 69.8 | 27.7 | 34.4 | 55.2 | 26.3 | 34.0 |
| `loop_keccak_unique` | 199,200 | 558 | 718 | 895 | 508 | 713 | 952 |
| `loop_memory` | 143,910 | 34.2 | 56.5 | 88.0 | 33.5 | 71.5 | 82.8 |
| `loop_staticcall` | 68,576 | 22.9 | 20.7 | 24.7 | 19.0 | 19.9 | 24.6 |
| `loop_storage` | 427,409 | 31.4 | 28.8 | 48.4 | 19.3 | 28.3 | 34.7 |
| `loop_transient_storage` | 540,116 | 71.0 | 101 | 145 | 63.8 | 92.2 | 121 |
| `onchain_lm_v2` | 456,640,284 | 130,482 | 232,927 | 291,124 | 129,131 | 230,603 | 282,365 |
| `precompile_bls12_381` | 29,320 | 3.37 | 3.65 | 3.68 | 3.18 | 4.46 | 3.67 |
| `precompile_bn254_pairing` | 140,120 | 509 | 618 | 620 | 528 | 615 | 620 |
| `precompile_ecrecover` | 25,676 | 22.4 | 37.2 | 30.1 | 22.3 | 34.1 | 30.0 |
| `precompile_kzg` | 73,988 | 736 | 1,160 | 1,071 | 854 | 1,033 | 1,037 |
| `precompile_modexp` | 3,699,628 | 1,131 | 1,072 | 1,048 | 1,156 | 1,043 | 1,088 |
| `precompile_p256verify` | 30,460 | 39.5 | 49.6 | 49.5 | 39.8 | 49.3 | 54.6 |
| `precompile_sha256` | 61,900 | 1.07 | 1.32 | 1.34 | 0.97 | 1.36 | 1.34 |
| `push0_proxy` | 23,652 | 0.50 | 0.21 | 0.47 | 0.59 | 0.13 | 0.26 |
| `seaport` | 24,051 | 1.10 | 0.89 | 1.01 | 1.21 | 0.62 | 0.74 |
| `snailtracer` | 205,087,902 | 32,939 | 45,546 | 50,827 | 28,856 | 44,308 | 53,124 |
| `succinct_staking` | 49,735 | 15.9 | 12.6 | 84.8 | 3.71 | 4.94 | 5.93 |
| `uniswap_v2_pair` | 23,568 | 0.95 | 0.74 | 0.74 | 0.86 | 0.33 | 0.36 |
| `uniswap_v3_pool` | 79,765 | 11.8 | 24.5 | 96.7 | 9.84 | 12.1 | 15.3 |
| `uniswap_v4_pool_manager` | 100,521 | 9.27 | 10.4 | 94.5 | 5.88 | 8.21 | 6.27 |
| `univ2_router` | 22,601 | 1.33 | 1.66 | 1.64 | 0.63 | 0.78 | 0.74 |
| `universal_router` | 116,932 | 71.0 | 43.8 | 191 | 41.0 | 37.5 | 39.0 |
| `usdc_proxy` | 25,644 | 1.04 | 0.89 | 7.57 | 0.55 | 0.30 | 0.33 |
| `usdt` | 41,285 | 3.28 | 4.58 | 27.8 | 2.71 | 2.90 | 4.98 |
| `weth` | 51,318 | 2.15 | 2.39 | 9.19 | 1.76 | 2.35 | 2.04 |

## What changed between the two builds

Each step kept all 66,652 EEST cases passing in adaptive, Tier 0 and Tier 1 modes. Where a row
quotes a workload, the two figures are the before and current builds from the table above; other
changes in the list contribute to the same figures.

| Change | Effect |
| --- | --- |
| Split the shared dispatch loop into `runT0` and `runT1` | The single loop kept gas, the program counter and the schedule pointer in stack slots. Each specialised loop holds its state in registers. |
| Moving stack pointer instead of a base and a depth | Stack reads and writes use one register and a constant offset. |
| Dense Tier 1 handler ids | The sparse opcode-valued ids compiled to two jump tables and two range tests. The dense ids compile to one table. |
| Fused binary operations | `PUSH+OP`, `DUPn+OP`, `SWAPn+OP` and `PUSH+SWAP1+OP` for all 19 binary opcodes, plus `DUPn+ISZERO+PUSH+JUMPI`, `DUPn+DUPm`, `SWAPn+SWAPm` and `SWAPn+POP`. |
| Compile threshold of one heat unit per four code bytes | Whole-contract analysis costs time in proportion to code size. Large contracts that run once now stay in Tier 0. `uniswap_v4_pool_manager` cold: 94.5 → 10.4 µs. `usdt` cold: 27.8 → 4.58 µs. |
| Zero-filled jump map | A zero entry means "no block here", so the map is one `memset` and invalid static jumps need no special case. |
| Division by reciprocal | Silk has no 128-bit integer, so the first 128-by-64 step used two hardware divisions. Knuth D now takes one table-seeded Newton reciprocal per division and estimates each digit with two multiplications. `loop_arithmetic` warm: 218 → 121 µs. |
| Wide arithmetic out of line | 64-bit fast paths of `MUL`, `DIV` and `MOD` stay inline; the multi-limb paths are calls, which keeps the dispatch loops small. |
| Keccak tail block by lanes | The last block is absorbed eight bytes at a time. `hash_10k` warm: 5,181 → 4,298 µs. |

## What did not work

- **Profile-guided optimization.** `SILK_PROFILE_GENERATE` fails at link time in this toolchain
  (see `SILK_BUGS.md`, entry 1).
- **Native CPU features.** `silk build` rejects `--cpu`, so BMI2 and ADX stay unused (entry 2).

## EEST throughput

The state-test runner takes 9 to 11 seconds per tier mode for all 66,652 cases on 4 forked
workers, including JSON parsing, signature recovery and the state root of every case.
