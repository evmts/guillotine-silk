# guillotine-silk

A two-tier Ethereum Virtual Machine interpreter written in [Silk](https://github.com/silk-lang/silk),
after the Zig [Guillotine](https://github.com/evmts/guillotine) design. It covers Frontier through
Osaka.

## Verification

All figures come from Cloudflare Containers (4 vCPU) through `scripts/cf_run.sh`.

| Check | Result |
| --- | --- |
| `silk check`, `silk build --release` | no errors, no warnings |
| `silk test --root src/tests.silk` | 17 / 17 |
| EEST `tests@v21.0.3` state tests, adaptive tiers | **66,652 / 66,652** |
| EEST, forced Tier 0 (`--tier 0`) | **66,652 / 66,652** |
| EEST, forced Tier 1 (`--tier 1`) | **66,652 / 66,652** |

The EEST runner fails on any state-root, log-hash or exception mismatch, on a fixture it cannot
parse, and on an empty selection. A negative control (warm `SLOAD` charged 101 gas in place of 100)
fails 1,619 cases, so a pass is evidence.

```sh
./scripts/check.sh    # silk check, unit tests, release build
./scripts/eest.sh     # all 66,652 cases in adaptive, Tier 0 and Tier 1 modes
```

## Layout

| Path | Contents |
| --- | --- |
| `src/u256.silk` | 256-bit word: four 64-bit limbs, one-limb fast paths, Knuth D division |
| `src/keccak.silk` | Keccak-256 |
| `src/state.silk` | pooled bump arena, account table, flat slot tables, undo journal |
| `src/analysis.silk` | per-fork opcode tables and the single-pass Tier 1 analyzer |
| `src/vm.silk` | the dispatch loop for both tiers, calls, creates, precompile dispatch |
| `src/tx.silk` | transaction validation, intrinsic gas, EIP-7702, fees |
| `src/trie.silk` | RLP and the Merkle Patricia state root |
| `src/eest.silk`, `src/bench.silk` | the state-test runner and the benchmark runner |
| `native/precompiles.c` | cryptographic precompiles over `/opt/evm-deps`, GMP and OpenSSL |
| `native/host.c` | arguments, files, JSON (yyjson), worker processes |

The EVM itself is Silk. C supplies the curve and hash libraries behind the precompiles and the
operating-system boundary. `build.silk` compiles and links both.
