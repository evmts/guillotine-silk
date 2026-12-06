# guillotine-silk

A two-tier Ethereum Virtual Machine interpreter written in [Silk](https://github.com/silk-lang/silk),
after the Zig [Guillotine](https://github.com/evmts/guillotine) design. It covers Frontier through
Osaka, including every precompile from `0x01` to `0x11` and P256VERIFY at `0x100`.

## Verification

All figures come from Cloudflare Containers (4 vCPU) through `scripts/cf_run.sh`. Nothing is
compiled or tested on a developer machine.

| Check | Result |
| --- | --- |
| `silk check`, `silk build --release` | no errors, no warnings |
| `silk test --root src/tests.silk` | 19 / 19 |
| EEST `tests@v21.0.3` state tests, adaptive tiers | **66,652 / 66,652** |
| EEST, forced Tier 0 (`--tier 0`) | **66,652 / 66,652** |
| EEST, forced Tier 1 (`--tier 1`) | **66,652 / 66,652** |
| 45 cross-EVM workloads against Zig `guillotine-compare`, cold and warm | **90 / 90** identical `success`, `gas_used`, `output_hex` |

The EEST runner fails on any state-root, log-hash or exception mismatch, on a fixture it cannot
parse, and on an empty selection. A negative control (warm `SLOAD` charged 101 gas in place of 100)
fails 1,619 cases, so a pass is evidence.

```sh
./scripts/check.sh    # silk check, unit tests, release build
./scripts/eest.sh     # all 66,652 cases in adaptive, Tier 0 and Tier 1 modes
./scripts/bench.sh    # 45 workloads, cold and warm, against the Zig reference runner
```

## Performance

Median time per transaction relative to the Zig reference runner, same container, 15 samples
(lower is better; 1.00 is a tie). [BENCHMARKS.md](BENCHMARKS.md) has every row and the method.

```
                      silk / zig time        speedup over the first
                      median   geomean       parity build (median)
  cold  (45 rows)      1.12     1.00               1.29x
  warm  (45 rows)      1.24     1.04               1.16x
```

Silk is faster than Zig on 19 cold rows and 14 warm rows. Zig is 1.5 to 3.3 times faster on the
tight arithmetic loops (`factorial`, `fibonacci`, `loop_arithmetic`).

## Design

```
            call / create
                  |
              invoke()            value transfer, precompiles, revert of state, logs, refunds
                  |
              execute()           picks a tier from the code's heat
             /         \
       runT0()          runT1()
   decode bytecode      run the schedule: BEGIN items check stack and gas per block,
   one opcode at a      static jumps hold their target item, fused items run
   time; prove jump     PUSH+OP, DUPn+OP, SWAPn+OP, compare+JUMPI ... as one step
   targets locally          ^
        |                   |
        +--- hot: compile --+     analysis.compile(): one pass over the bytecode
                  |
              slowOp()            storage, memory ranges, logs, calls, creates
```

- **Tier 0** runs cold code with no preparation. It checks the stack and charges static gas from a
  per-fork table. It proves a jump target with a 32-byte backstep from the target, so it never
  scans a contract from offset zero.
- **Tier 1** runs code that earned a schedule: one heat unit per four code bytes, two units per
  call and one per taken jump. A frame that turns hot at a jump continues in Tier 1 at the target.
  `--tier 0` and `--tier 1` force one tier for every frame.
- **Memory.** A world owns one bump arena whose chunks return to a process pool. Accounts sit in a
  fixed bucket table; each account has a flat, linearly probed slot table of stable slot
  addresses. The undo journal stores the address and old value of each changed word. All nested
  frames share one lazily mapped EVM stack region and one memory buffer per call depth. There is
  no garbage collector and no reference counting.
- **Arithmetic.** `U256` is four 64-bit limbs. `MUL`, `DIV` and `MOD` take a one-limb path inline.
  Division is Knuth D with a reciprocal in place of hardware 128-by-64 division.

## Layout

| Path | Contents |
| --- | --- |
| `src/u256.silk` | 256-bit word: four 64-bit limbs, one-limb fast paths, Knuth D division |
| `src/keccak.silk` | Keccak-256 |
| `src/state.silk` | pooled bump arena, account table, flat slot tables, undo journal |
| `src/analysis.silk` | per-fork opcode tables and the single-pass Tier 1 analyzer |
| `src/vm.silk` | `runT0`, `runT1`, the out-of-line operations, calls, creates, precompile dispatch |
| `src/tx.silk` | transaction validation, intrinsic gas, EIP-7702, fees |
| `src/trie.silk` | RLP and the Merkle Patricia state root |
| `src/eest.silk`, `src/bench.silk` | the state-test runner and the benchmark runner |
| `src/tests.silk` | unit tests |
| `native/precompiles.c` | cryptographic precompiles over `/opt/evm-deps`, GMP and OpenSSL |
| `native/host.c` | arguments, files, JSON (yyjson), worker processes |

The EVM itself is Silk: the interpreter, gas rules, state, journal, transaction rules, RLP, trie,
Keccak-256, and the ECRECOVER address derivation and IDENTITY precompiles. C supplies the curve and
hash libraries behind the other precompiles and the operating-system boundary. `build.silk`
compiles and links both. `silk.toml` names the `evm_deps` archive, which `scripts/cf_run.sh` maps
to `/opt/evm-deps` in the container.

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
`silk build --release` produces one executable, `guillotine-silk`; `scripts/build.sh` publishes it
as `build/guillotine-silk-bench` and `build/guillotine-silk-eest`, and the arguments select the
tool. `GUILLOTINE_SILK_TIER=0` or `1` forces a tier in the benchmark runner.

## Limits

- The executable targets Linux x86-64 in the project container. The host shim re-executes itself
  once to raise the stack limit to 1 GiB for 1,025-deep call chains.
- The EEST runner parallelises with forked worker processes, not threads.
- Profile-guided optimization and native CPU features are unavailable in the pinned toolchain;
  see [SILK_BUGS.md](SILK_BUGS.md).
