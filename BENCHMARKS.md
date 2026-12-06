# Benchmarks

## Regional compilation and tracing sprint

Cloudflare jobs `503fc86ae92c68a827212d14` (A) and `176d2a60e5d5b62971d17ca9` (B) each ran Zig, the previous Silk revision
`ce34d9a02b17459d3a44fd6133914c0575ca75d2`, and this revision in sequence for each
workload and mode. Both Silk binaries used the same release toolchain and flags. The baseline
sources came from `jj file show -r @-` and were built in the same container. The harness
requested three warmups and 15 samples per row. In each run **90/90** rows matched on workload,
success, gas used and output bytes.

The table reports geometric means of **reference time divided by new Silk time** across 45
workloads. Higher is faster. The historical section below uses the inverse convention for
Silk/Zig time. Shared CPU contention especially affects short workloads. See
[the timing audit](PERF_REVIEW.md) for setup differences.

| Mode | Speed vs Zig | Wins vs Zig | Speed vs previous Silk | Wins vs previous Silk |
| --- | ---: | ---: | ---: | ---: |
| A cold | 1.077× | 18/45 | 0.990× | 16/45 |
| A warm | 0.870× | 12/45 | 0.844× | 16/45 |
| B cold | 1.023× | 22/45 | 0.992× | 23/45 |
| B warm | 0.987× | 15/45 | 1.063× | 22/45 |

All three arithmetic loops improved against previous Silk in both modes and containers.
Warm speedups were 1.25–1.58× for `factorial`, 1.87–2.90× for `fibonacci` and 1.32–1.76×
for `loop_arithmetic`. Zig still won `loop_arithmetic` throughout. The warm suite went in
opposite directions across runs. Cold `loop_memory`, cold `loop_staticcall` and both modes
of `universal_router` regressed against previous Silk in both runs. These data do not
establish an overall speedup.

<details>
<summary>Run A · all 45 workloads</summary>

Median nanoseconds per transaction. Before is Silk at `ce34d9a0`.

| Workload | Zig cold | Silk cold | Before cold | Zig warm | Silk warm | Before warm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `aggregation_router_v6` | 522,580 | 368,971 | 291,850 | 170,560 | 234,530 | 237,160 |
| `airdrop` | 1,380 | 1,030 | 930 | 790 | 450 | 350 |
| `balancer_vault` | 107,030 | 105,940 | 112,230 | 41,880 | 65,470 | 58,040 |
| `bswap64` | 1,730 | 1,420 | 1,200 | 1,080 | 830 | 700 |
| `bswap64_opt` | 2,600 | 2,340 | 1,390 | 1,130 | 780 | 1,050 |
| `burntpix` | 41,719,620 | 50,421,324 | 44,939,711 | 39,775,549 | 52,851,645 | 48,193,783 |
| `cold_large_contract` | 750 | 200 | 250 | 920 | 160 | 110 |
| `counter` | 1,520 | 570 | 490 | 1,880 | 620 | 270 |
| `curve_3pool` | 42,120 | 53,870 | 46,010 | 22,240 | 39,310 | 32,920 |
| `curve_stableswap` | 63,500 | 107,990 | 126,900 | 57,890 | 89,270 | 96,790 |
| `curve_tricrypto2` | 101,610 | 124,550 | 119,821 | 44,240 | 77,050 | 77,930 |
| `deep_call_revert` | 177,780 | 12,270 | 11,790 | 17,850 | 11,420 | 12,300 |
| `entry_point_v0_7` | 280,010 | 315,410 | 254,700 | 175,140 | 321,961 | 272,450 |
| `erc20_transfer` | 7,714,063 | 9,087,995 | 9,073,384 | 9,947,605 | 10,523,985 | 8,494,535 |
| `factorial` | 22,650 | 36,790 | 39,610 | 33,750 | 27,490 | 43,570 |
| `fiat_token` | 2,540 | 870 | 1,340 | 840 | 1,360 | 360 |
| `fibonacci` | 19,800 | 17,860 | 36,090 | 28,670 | 18,110 | 33,870 |
| `hash_10k` | 4,180,372 | 5,423,312 | 5,321,372 | 3,785,092 | 5,526,643 | 7,022,023 |
| `loop_arithmetic` | 63,730 | 97,370 | 165,280 | 74,020 | 121,071 | 159,410 |
| `loop_create2_deploy` | 77,390 | 38,150 | 40,880 | 73,100 | 37,340 | 57,520 |
| `loop_keccak_unique` | 786,061 | 907,161 | 980,091 | 800,461 | 914,190 | 1,100,740 |
| `loop_memory` | 61,360 | 94,160 | 79,870 | 66,600 | 149,940 | 79,090 |
| `loop_staticcall` | 36,110 | 43,120 | 37,050 | 38,370 | 46,960 | 29,950 |
| `loop_storage` | 53,090 | 45,470 | 43,060 | 39,060 | 44,640 | 39,290 |
| `loop_transient_storage` | 95,970 | 112,480 | 129,380 | 93,480 | 132,921 | 131,510 |
| `onchain_lm_v2` | 232,363,821 | 358,230,251 | 383,247,682 | 259,493,924 | 396,936,880 | 345,436,155 |
| `precompile_bls12_381` | 4,370 | 5,400 | 5,350 | 4,100 | 5,431 | 5,360 |
| `precompile_bn254_pairing` | 695,301 | 1,025,521 | 1,173,631 | 786,350 | 1,205,560 | 1,200,321 |
| `precompile_ecrecover` | 35,800 | 44,450 | 44,360 | 34,260 | 56,800 | 44,610 |
| `precompile_kzg` | 1,099,671 | 1,654,330 | 1,966,401 | 1,212,310 | 1,546,381 | 1,585,161 |
| `precompile_modexp` | 1,523,511 | 1,553,341 | 1,785,871 | 1,531,191 | 1,678,791 | 1,860,051 |
| `precompile_p256verify` | 67,090 | 78,820 | 78,160 | 74,990 | 99,471 | 85,670 |
| `precompile_sha256` | 2,070 | 2,170 | 1,970 | 1,600 | 2,570 | 1,930 |
| `push0_proxy` | 930 | 360 | 320 | 640 | 290 | 190 |
| `seaport` | 1,890 | 1,360 | 1,320 | 1,980 | 1,720 | 860 |
| `snailtracer` | 62,688,550 | 81,434,179 | 73,850,745 | 53,896,056 | 80,059,718 | 73,306,105 |
| `succinct_staking` | 42,520 | 23,320 | 21,450 | 6,840 | 9,090 | 10,340 |
| `uniswap_v2_pair` | 1,530 | 1,180 | 2,450 | 950 | 1,260 | 460 |
| `uniswap_v3_pool` | 29,350 | 52,980 | 28,920 | 11,670 | 21,590 | 19,880 |
| `uniswap_v4_pool_manager` | 20,650 | 25,580 | 18,630 | 12,710 | 26,700 | 12,580 |
| `univ2_router` | 4,070 | 4,680 | 2,820 | 1,130 | 3,880 | 2,140 |
| `universal_router` | 131,050 | 115,560 | 101,770 | 57,370 | 69,310 | 59,860 |
| `usdc_proxy` | 1,530 | 1,560 | 1,440 | 1,520 | 2,240 | 510 |
| `usdt` | 9,610 | 7,480 | 12,160 | 5,100 | 5,160 | 6,270 |
| `weth` | 3,250 | 5,450 | 3,490 | 2,820 | 2,530 | 3,310 |

</details>
<details>
<summary>Run B · all 45 workloads</summary>

Median nanoseconds per transaction. Before is Silk at `ce34d9a0`.

| Workload | Zig cold | Silk cold | Before cold | Zig warm | Silk warm | Before warm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `aggregation_router_v6` | 282,003 | 254,622 | 228,553 | 128,843 | 220,000 | 169,173 |
| `airdrop` | 971 | 731 | 750 | 521 | 261 | 240 |
| `balancer_vault` | 62,243 | 63,135 | 55,974 | 34,342 | 44,547 | 36,766 |
| `bswap64` | 972 | 892 | 821 | 661 | 831 | 461 |
| `bswap64_opt` | 1,012 | 972 | 882 | 961 | 441 | 610 |
| `burntpix` | 23,661,862 | 26,472,209 | 27,714,663 | 19,837,223 | 28,076,155 | 29,131,589 |
| `cold_large_contract` | 470 | 130 | 120 | 360 | 90 | 90 |
| `counter` | 851 | 341 | 300 | 631 | 200 | 250 |
| `curve_3pool` | 12,248 | 28,913 | 30,366 | 11,488 | 18,427 | 16,755 |
| `curve_stableswap` | 44,527 | 63,545 | 91,237 | 27,811 | 54,021 | 57,686 |
| `curve_tricrypto2` | 75,103 | 74,992 | 82,604 | 21,722 | 59,429 | 51,147 |
| `deep_call_revert` | 130,836 | 10,937 | 5,758 | 11,898 | 5,748 | 6,420 |
| `entry_point_v0_7` | 213,751 | 212,999 | 174,511 | 169,674 | 316,996 | 505,609 |
| `erc20_transfer` | 5,494,834 | 6,080,373 | 6,598,760 | 7,505,742 | 6,929,637 | 7,401,265 |
| `factorial` | 13,049 | 12,158 | 28,612 | 12,328 | 25,368 | 31,728 |
| `fiat_token` | 771 | 661 | 531 | 501 | 511 | 701 |
| `fibonacci` | 11,307 | 8,773 | 26,119 | 15,793 | 9,154 | 26,510 |
| `hash_10k` | 2,985,199 | 3,737,788 | 4,062,125 | 2,996,936 | 5,135,975 | 4,068,585 |
| `loop_arithmetic` | 51,567 | 72,499 | 121,903 | 56,144 | 71,997 | 127,031 |
| `loop_create2_deploy` | 53,971 | 25,679 | 28,202 | 68,343 | 25,198 | 36,495 |
| `loop_keccak_unique` | 535,643 | 679,149 | 696,906 | 569,034 | 832,128 | 682,003 |
| `loop_memory` | 40,110 | 86,930 | 53,730 | 38,117 | 46,019 | 54,733 |
| `loop_staticcall` | 19,559 | 31,477 | 20,671 | 18,849 | 19,860 | 19,910 |
| `loop_storage` | 31,307 | 27,230 | 27,561 | 20,270 | 23,445 | 37,066 |
| `loop_transient_storage` | 71,036 | 67,492 | 94,392 | 84,347 | 74,652 | 111,527 |
| `onchain_lm_v2` | 129,771,918 | 189,148,577 | 246,448,069 | 130,735,865 | 180,173,451 | 236,178,771 |
| `precompile_bls12_381` | 2,895 | 4,307 | 3,676 | 3,465 | 3,745 | 3,716 |
| `precompile_bn254_pairing` | 499,860 | 659,039 | 662,514 | 497,196 | 668,192 | 626,580 |
| `precompile_ecrecover` | 22,544 | 30,115 | 33,791 | 23,315 | 30,005 | 40,941 |
| `precompile_kzg` | 788,293 | 1,065,439 | 1,100,752 | 764,086 | 1,071,157 | 1,049,254 |
| `precompile_modexp` | 1,108,343 | 1,028,763 | 1,041,984 | 1,222,074 | 1,014,903 | 1,004,978 |
| `precompile_p256verify` | 39,900 | 50,256 | 51,958 | 40,000 | 50,105 | 54,551 |
| `precompile_sha256` | 1,092 | 1,322 | 1,352 | 991 | 1,462 | 1,332 |
| `push0_proxy` | 510 | 200 | 190 | 380 | 170 | 130 |
| `seaport` | 2,453 | 942 | 921 | 841 | 641 | 630 |
| `snailtracer` | 38,573,986 | 44,239,187 | 48,389,604 | 29,415,295 | 41,276,061 | 44,176,652 |
| `succinct_staking` | 17,346 | 16,715 | 11,738 | 3,795 | 5,137 | 8,674 |
| `uniswap_v2_pair` | 1,042 | 781 | 762 | 571 | 371 | 331 |
| `uniswap_v3_pool` | 14,882 | 18,308 | 19,289 | 9,895 | 11,588 | 9,955 |
| `uniswap_v4_pool_manager` | 6,009 | 11,737 | 10,546 | 5,819 | 6,320 | 6,069 |
| `univ2_router` | 1,342 | 2,875 | 1,643 | 641 | 721 | 731 |
| `universal_router` | 67,351 | 62,334 | 43,716 | 45,599 | 55,593 | 39,059 |
| `usdc_proxy` | 1,111 | 1,061 | 891 | 882 | 400 | 270 |
| `usdt` | 3,495 | 5,147 | 4,647 | 2,673 | 2,964 | 2,914 |
| `weth` | 2,193 | 2,975 | 2,464 | 1,752 | 1,642 | 1,583 |

</details>

### Verification and profiles

Cloudflare job `7c0bec0e4977bcd6a764824d` ran the checker, 24 unit tests and all 66,652
Frontier–Osaka state tests in each of adaptive, forced Tier 0 and forced Tier 1.
Job `a5e6e022ae59d558bd3d2574` compared 90 profile outcomes with Zig and matched all step
records with the C peer on `counter`, `deep_call_revert`, `factorial`, `fibonacci` and
`loop_arithmetic`. The script also checks escaped workload names, an exceptional halt, stack
order, memory growth, precompile counts and rankings against the NDJSON stream.

| Warm workload | EVM opcodes | Dispatches | Key fusion count |
| --- | ---: | ---: | --- |
| factorial | 18,018 | 8,015 | 1,000 DUP1_SWAP2_MUL |
| fibonacci | 18,018 | 6,015 | 1,000 DUP2_DUP2_ADD_SWAP2_POP_SWAP1 |
| loop_arithmetic | 38,920 | 26,634 | 2,048 PUSH_SWAP1_DIV |

The first iteration (job `42d6380b87ad989b26905d25`) took 10,015 dispatches on each of
the first two workloads. Combining the update of a deeper counter and the two-word addition
and rotation removed 2,000 and 4,000 dispatches respectively. Dispatch counts include BEGIN
headers and links. Timings above come from the ordinary benchmark loop.

## Historical Milestone 4 comparison

All numbers come from one Cloudflare Container (4 vCPU, x86-64, `silk v0.1.0-dev.119`), job
`a273d8b509d2e9f3a2f4700b`. Nothing was built or timed on a developer machine.

### Method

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

### Result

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

### What changed between the two builds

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

### What did not work

- **Profile-guided optimization.** `SILK_PROFILE_GENERATE` fails at link time in this toolchain
  (see `SILK_BUGS.md`, entry 1).
- **Native CPU features.** `silk build` rejects `--cpu`, so BMI2 and ADX stay unused (entry 2).

### EEST throughput

The state-test runner takes 9 to 11 seconds per tier mode for all 66,652 cases on 4 forked
workers, including JSON parsing, signature recovery and the state root of every case.
