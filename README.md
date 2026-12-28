# guillotine-silk

> **guillotine-silk passes 100% of the official Ethereum state tests** (66,652/66,652 EEST v21.0.3, Frontier–Osaka). Its primary purpose is to serve as a cross-language testbed for improving the official [Zig Guillotine EVM](https://github.com/evmts/guillotine). Everyone is welcome to fork it.

A two-tier Ethereum Virtual Machine interpreter written in [Silk](https://github.com/silk-lang/silk),
after the Zig [Guillotine](https://github.com/evmts/guillotine) design. It covers Frontier through
Osaka, including every precompile from `0x01` to `0x11` and P256VERIFY at `0x100`.

## Verification

Run the commands below from a machine with an authenticated `cfbox` installation. All builds,
tests, fixtures and benchmarks run in a 4-vCPU Cloudflare Container through `scripts/cf_run.sh`.
It installs Silk `11721-3c56c788aea8` and checks the Linux x86-64 archive against the pinned
SHA-256 from the [official release manifest](https://releases.silklang.org/releases.json).
For a compiler-only check, run `NEED_DEPS=0 ./scripts/cf_run.sh 'silk -fsyntax-only src/main.silk'`.

| Check | Result |
| --- | --- |
| `silk -fsyntax-only src/main.silk`, `silk build --backend=llvm -O3` | no errors, no warnings |
| `silk test --backend=llvm -O2` | 24 / 24 |
| EEST `tests@v21.0.3` state tests, adaptive tiers | **66,652 / 66,652** |
| EEST, forced Tier 0 (`--tier 0`) | **66,652 / 66,652** |
| EEST, forced Tier 1 (`--tier 1`) | **66,652 / 66,652** |
| 45 cross-EVM workloads against Zig `guillotine-compare`, cold and warm | **90 / 90** identical `success`, `gas_used`, `output_hex` |

The previous toolchain’s trace checks matched 90 profile outcomes against Zig and five complete opcode streams
against the C peer, including nested calls and reverts.

The EEST runner fails on any state-root, log-hash or exception mismatch, unusable fixtures,
invalid transaction selections, inconsistent signed fields, worker errors and empty selections.
Both fixture sources must supply 10,693 JSON files. For each tier, `scripts/eest.sh` requires
66,652 passes unless given a nonempty `--filter`. Use `TIERS="1"` to select just Tier 1.
The standalone runner accepts `--expected-cases N` to check a custom suite.
A negative control (warm `SLOAD` charged 101 gas in place of 100)
fails 1,619 cases, so a pass is evidence.

```sh
./scripts/check.sh    # syntax check, unit tests, release build
./scripts/cf_run.sh './scripts/build.sh && python3 scripts/check_cli.py'
python3 -m unittest discover -s scripts -p 'test_*.py'
node --test scripts/test_r2_put.mjs
./scripts/eest.sh     # all 66,652 cases in adaptive, Tier 0 and Tier 1 modes
./scripts/bench.sh    # 45 workloads, cold and warm, against the Zig reference runner
NEED_BENCH=1 ./scripts/cf_run.sh './scripts/build.sh && python3 scripts/check_precompiles.py'
```

`check_precompiles.py` calls `h_precompile` in `build/libguillotine.so` and the same precompile in the
Zig runner, on the six forks from Byzantium to Osaka that added or repriced one. Success, gas and
output must match with ample gas, at the exact fee and one gas below it. Most cases also pin the exact
result that the EIP requires. The script checks that wrong inputs, an older fork's fees and a runner
recorded from another revision are rejected. It does not run the Silk interpreter unless
`--peer guillotine-silk=build/guillotine-silk-bench` is given. Inside the container, an alternate library can use `-DEVM_DEPS='"/path/to/evm-deps"'`. Set `GUILLOTINE_LIB`, `ZIG_RUNNER` and `WORKLOADS` to the matching paths.

## Performance

Before this compiler migration, two Cloudflare runs compared all 45 workloads against Zig and the previous Silk revision
(`ce34d9a0`). Each row uses 15 samples. Values are geometric means of reference time divided
by Silk time, so higher is faster.

| Run and mode | Speed vs Zig | Wins vs Zig | Speed vs previous Silk | Wins vs previous Silk |
| --- | ---: | ---: | ---: | ---: |
| A cold | 1.077× | 18/45 | 0.990× | 16/45 |
| A warm | 0.870× | 12/45 | 0.844× | 16/45 |
| B cold | 1.023× | 22/45 | 0.992× | 23/45 |
| B warm | 0.987× | 15/45 | 1.063× | 22/45 |

All three arithmetic loops improved over the previous Silk build in both runs.
The suite results varied across containers. [BENCHMARKS.md](BENCHMARKS.md) includes the full
paired timings and regressions.

## Design

```
            call / create
                  |
              invoke()            value transfer, precompiles, revert of state, logs, refunds
                  |
              execute()           selects a tier at each region entry
             /         \
       runT0()          runT1()
   decode bytecode      run the schedule: BEGIN items check stack and gas per block,
   one opcode at a      static jumps carry byte offsets, fused items run
   time; prove jump     PUSH+OP, DUPn+OP, SWAPn+OP, compare+JUMPI ... as one step
   targets locally          ^
        |                   |
        +--- hot: compile --+     analysis.region() emits one region
                  |
              slowOp()            storage, memory ranges, logs, calls, creates
```

- **Tier 0** runs cold code with no preparation. It checks the stack and charges static gas from a
  per-fork table. The jump validator searches back in 32-byte windows. After 64 overlapping
  PUSH candidates it falls back to decoding from offset zero.
- **Tier 1** compiles an entry or JUMPDEST on its third visit. A frame can move between tiers
  without restarting. The top word lives in four local limbs across scheduled operations.
  Forced Tier 1 and warm benchmark caches compile whole contracts. Code over 49,152 bytes
  always uses Tier 0.
- **Memory.** A world owns one bump arena whose chunks return to a process pool. Accounts sit in a
  fixed bucket table; each account has a flat, linearly probed slot table of stable slot
  addresses. A 64-entry memo caches recent slots across accounts. The undo journal stores the
  address and old value of each changed word. All nested frames share one lazily mapped EVM stack
  region and one memory buffer per call depth. There is no garbage collector or reference counting.
- **Arithmetic.** `U256` is four 64-bit limbs. `MUL`, `DIV` and `MOD` take a one-limb path inline.
  Division is Knuth D with a reciprocal in place of hardware 128-by-64 division.

## Layout

| Path | Contents |
| --- | --- |
| `src/word.silk` | 256-bit word: four 64-bit limbs, one-limb fast paths, Knuth D division |
| `src/keccak.silk` | Keccak-256 |
| `src/state.silk` | pooled bump arena, account table, flat slot tables, undo journal |
| `src/analysis.silk` | per-fork opcode tables and the single-pass Tier 1 analyzer |
| `src/vm.silk` | `runT0`, `runT1`, the out-of-line operations, calls, creates, precompile dispatch |
| `src/tx.silk` | transaction validation, intrinsic gas, EIP-7702, fees |
| `src/trie.silk` | RLP and the Merkle Patricia state root |
| `src/eest.silk`, `src/bench.silk` | the state-test runner and the benchmark runner |
| `src/observe.silk` | EIP-3155 step output and fleet profiles |
| `src/tests.silk` | unit tests |
| `scripts/step_diff.py` | step-by-step comparison with go-ethereum and revm traces |
| `native/precompiles.c` | cryptographic precompiles over `/opt/evm-deps`, GMP and OpenSSL |
| `native/host.c` | arguments, files, JSON (yyjson), worker processes |

The EVM itself is Silk: the interpreter, gas rules, state, journal, transaction rules, RLP, trie,
Keccak-256, and the ECRECOVER address derivation and IDENTITY precompiles. C supplies the curve and
hash libraries behind the other precompiles and the operating-system boundary. `scripts/build.sh`
uses Clang 19 to build the shared host library `build/libguillotine.so`. Both targets in
`tasks.silk` link that library. Keep it in the build directory when running either executable. On an R2 cache miss, `scripts/deps.sh` and
`scripts/fixtures.sh` fetch checksum-pinned sources inside the container.

## Benchmark runner

`guillotine-silk-bench` takes the same arguments as the Zig `guillotine-compare` runner and prints
one JSON line:

```
guillotine-silk-bench --workload <path.json> --engine guillotine-silk --mode <cold|warm> \
  --warmup <N> --min-samples <N> --max-samples <N> --target-ms <N>

{"status":"ok","engine":"guillotine-silk","workload":"...","mode":"warm","success":true,
 "gas_used":12345,"output_hex":"0x...","samples":15,"median_ns":1234,"mean_ns":1234,
 "min_ns":1200,"p95_ns":1300}
```

`cold` builds a fresh world for every sample, so no schedule survives between samples. `warm`
keeps the schedules of the reference run, as a node keeps analysed code between blocks.
`silk build --backend=llvm -O3` produces one executable, `guillotine-silk`; `scripts/build.sh` publishes it
as `build/guillotine-silk-bench` and `build/guillotine-silk-eest`, and the arguments select the
tool. `GUILLOTINE_SILK_TIER=0` or `1` forces a tier in the benchmark runner.

Workloads require a block object, an accounts array and a transaction object containing
`caller`, `to`, `gas_limit` and `input`. Code and input must encode whole bytes. Quantities
can use odd numbers of hex digits. Invalid input exits with status 2. A call below intrinsic
gas or the applicable calldata floor reports `success=false` and consumes its limit.

### Tracing

Append `--trace <path|->` for one Tier 0 execution with a pre-op NDJSON record per instruction
and a final summary. Gas cost is the static charge, zero for fully dynamic fees. Use
`--trace-profile <path|->` for one schema-v1 JSON object in the selected mode. A dash sends
output to stdout. Both flags bypass sampling and are mutually exclusive.

```sh
NEED_BENCH=1 ./scripts/cf_run.sh './scripts/build.sh && build/guillotine-silk-bench --workload /tmp/workloads/counter.json --trace -'
NEED_BENCH=1 ./scripts/cf_run.sh './scripts/build.sh && build/guillotine-silk-bench --workload /tmp/workloads/factorial.json --mode cold --trace-profile -'
NEED_BENCH=1 ./scripts/cf_run.sh './scripts/build.sh && python3 scripts/check_trace.py'
```

For workloads with step traces, `check_trace.py` compares the top 20 distinct opcodes
and trigrams with the step histogram in both modes. Ties at the cutoff may appear in
any order. Run `python3 scripts/test_check_trace.py` for the offline ranking tests.

The profile times the ordinary transaction call. Separate replays count dispatches and raw
opcodes, and must match its outcome. [PERF_REVIEW.md](PERF_REVIEW.md) covers the timing
boundaries, cache keys, stack guards and remaining costs.

### Comparing steps with go-ethereum or revm

`scripts/step_diff.py` finds the first instruction where a `--trace` run and another EVM disagree.
It rewrites a workload as a state test, which go-ethereum's `evm` and revm's `revme` both run, and
compares the traces. It needs only Python. The reference tools are not part of the container.

```sh
python3 scripts/step_diff.py export counter.json counter.state.json
build/guillotine-silk-bench --workload counter.json --trace silk.jsonl        # in the container
evm statetest --trace --trace.format json counter.state.json > geth.jsonl 2>&1
revme statetest --json counter.state.json > revm.jsonl 2>&1
python3 scripts/step_diff.py diff silk.jsonl geth.jsonl --workload counter.json
python3 scripts/test_step_diff.py                                            # its unit tests
```

Both reference tools report a root mismatch after the trace, because the exported test has no
expected roots. The exit status is 0 if the traces agree, 1 if they diverge and 2 if an input is
truncated or unusable. Every step compares `pc`, `op`, `gas`, `depth`, `memSize` and the stack;
the end compares success, output and gas. A workload that a reference EVM would reject, such as
one above the Osaka transaction gas cap, is refused at export. Supply an explicit chain ID of
one and a sender account with a positive nonce below the uint64 maximum. Export subtracts one
from that nonce so the state-test increment restores the benchmark's execution-time value.
When comparing a direct precompile call with go-ethereum, pass `--workload` so the tool can
derive transaction gas without an initial opcode record.

### Code cache

`GUILLOTINE_SILK_CODE_CACHE=<MiB>` keeps Tier 1 schedules across worlds in one process, such as
EEST cases and `--mode cold` samples. It is off by default. See [src/codecache.silk](src/codecache.silk).

## Limits

- The executable targets Linux x86-64 in the project container. The host shim re-executes itself
  once to raise the stack limit to 1 GiB for 1,025-deep call chains.
- The EEST runner parallelises with forked worker processes, not threads.
- [SILK_BUGS.md](SILK_BUGS.md) records compiler limitations by toolchain version.

## Checking documented behavior

The [jump tests](src/tests.silk) check that a `0x5b` byte inside PUSH data is not a valid jump destination. The [call tests](src/edge_tests.silk) compare a successful child call with REVERT and INVALID. A failed child leaves no log or refund from its attempted writes.

Run the selected checks in a Cloudflare Container from the repository root.

```sh
./scripts/check.sh
```

Update this page in the same change as a [linked test](.smithers/doc-tests.json). The [Smithers check](https://github.com/smithersai/action/blob/201f5da6e2334d60b13ad220f33c391a5403cbab/docs/impact.md) on GitHub checks that dependency. Compilation and test execution stay in Cloudflare.
