# `evmts/guillotine-silk` — Agent Instructions

Open-source **Silk** (`silk-lang/silk`, systems language with explicit ownership, algebraic effects, zero GC, LLVM backend) reimplementation of the **Guillotine EVM interpreter**.

## Hard Rules

1. **Cloudflare Containers ONLY (`./scripts/cf_run.sh`):**
   - NEVER compile Silk/C or download EEST fixtures locally on the Mac!
   - ALWAYS run `silk check`, `silk test`, `silk build --release`, EEST (`NEED_EEST=1 ./scripts/cf_run.sh '...'`), and benchmarks (`NEED_BENCH=1 ./scripts/cf_run.sh '...'`) inside Cloudflare Containers via `./scripts/cf_run.sh`.
2. **Use `jj` ONLY (never raw `git`):**
   - Always commit and push verified milestones directly to `main` via `jj` (`jj --no-pager describe -m "..."`, `jj --no-pager bookmark set main -r @`, `jj --no-pager git push --bookmark main`, `jj --no-pager new`).
3. **Zero Tolerance:**
   - Zero stubs, zero skipped EEST cases, zero ignored errors, zero parity diffs.
   - Mission-critical financial infrastructure: every consensus rule (Frontier through Osaka) must be exact.
   - If you hit a Silk compiler bug or ICE, document it concisely in `SILK_BUGS.md` with a minimal repro (and work around cleanly in valid Silk — remember `/Users/williamcory/ts-silk/SILK_BUGS.md` documents known `silk v0.1.0-dev.119` quirks like `OWN0011` no two-phase borrow for `self.method(self.copyField)`, `SEM0036` bind slice before indexing assignment, and `silk clean` on stale incremental cache!).

## Reference Documentation (Read-Only on Local Host)

- **Silk Language Reference, Compiler & Stdlib:** `/Users/williamcory/silk/`
  - Language reference specs: `/Users/williamcory/silk/reference/` (esp. `foreign-call-contracts.md`, `unsafe-intrinsics-and-targets.md`, `native-pointer-boundary.md`, `compilation-profiles.md`, `ownership-and-borrowing.md`, `effect-contracts.md`, `native-clocks.md`)
  - Silk standard library: `/Users/williamcory/silk/stdlib/silk/` (`crypto`, `json`, `simd`, `concurrency`, `collections`, `mem`, `num`, `system`, `io`, `time`, `testing`)
  - Real-world Silk project & compiler bug notes: `/Users/williamcory/ts-silk/` (`SILK_BUGS.md`, `silk.toml`, `src/`)
- **Zig Guillotine Reference EVM:** `/Users/williamcory/Guillotine/` (consensus rules, Tier 0 lazy JUMPDEST + Tier 1 fused dispatch architecture, compare runner JSON contract in `bench/compare/runners/guillotine/main.zig`)
- **Peer Ports (for C-deps wrapper reference):** `/tmp/guillotine-cf/guillotine-c/src/pre.c` and `/tmp/guillotine-cf/guillotine-swift/Sources/CEvmDeps/` show exact linking against `/opt/evm-deps`.

## Cloudflare Container Environment

Inside `./scripts/cf_run.sh`:
- **Silk toolchain:** `/opt/silk/bin/silk` (`SILK_HOME=/opt/silk`, pinned to `0.1.0-dev.119` or installed `dev` toolchain)
- **Native C Crypto Deps (`/opt/evm-deps`):**
  - Prebuilt static archives: `libsecp256k1.a`, `libblst.a`, `libckzg.a`, `libmcl.a`, `libyyjson.a`, `trusted_setup.txt` + headers in `/opt/evm-deps/include`
  - System libraries: `libgmp-dev` (`-lgmp`), `libssl-dev` (`-lcrypto`), `clang`, `lld`, `python3`
  - `scripts/cf_run.sh` automatically registers `[native.override.evm_deps] path = "/opt/evm-deps"` in `$SILK_HOME/native-overrides.toml`!
  - In `build.silk`, use `Plan.compileNative(...)`, `Plan.linkArchive(native, sourcePath("evm_deps:lib/libsecp256k1.a"))`, `Plan.linkLibrary(native, "gmp")`, etc. (see `/Users/williamcory/silk/reference/unsafe-intrinsics-and-targets.md` lines 1187–1260 and `/Users/williamcory/silk/stdlib/silk/build/plan.silk`). Note: Silk's stdlib also ships pure-Silk `silk.crypto.{sha3,sha2,ripemd160,blake2b,secp256k1,p256,modular}` — use pure Silk where fast/clean AND/OR link `/opt/evm-deps` C crypto for BN254 (`libmcl.a`), BLS12-381 (`libblst.a`), KZG (`libckzg.a`), `secp256k1`, `gmp`, `crypto` (just like `guillotine-swift` and `guillotine-cpp`!).
- **EEST Fixtures (`NEED_EEST=1`):** `/tmp/eest/fixtures/state_tests/` (`tests@v21.0.3`, **66,652** Frontier..Osaka state-test post cases across 10,693 JSON files; ignore `Amsterdam` which is outside Frontier..Osaka).
- **Benchmark Harness (`NEED_BENCH=1`):**
  - Zig reference binary: `/tmp/bins/guillotine-compare`
  - 45 cross-EVM workloads: `/tmp/workloads/manifest.json` and `/tmp/workloads/*.json`

## Architecture Goals (Guillotine in Idiomatic High-Performance Silk)

1. **Core EVM Interpreter in Pure Silk:**
   - **Tier 0 (Cold Baseline):** Lazy local JUMPDEST validation (Guillotine's 32-byte backstep proof — no upfront full-contract scan!), zero-allocation cold execution, exact per-fork gas/stack semantics.
   - **Tier 1 (Hot Fused Dispatch Schedule):** Single-pass bytecode analyzer producing a compact dispatch schedule with basic-block gas + stack min/max batching, static jump target resolution, and superinstruction fusion (`PUSH+ADD/SUB/MUL/AND/SHL/SHR/MSTORE/MLOAD`, `ISZERO+PUSH+JUMPI`, `LT/GT/EQ+PUSH+JUMPI`, `PUSH+JUMP`, `AND_MASK160`, `DUP2+MSTORE`, `SWAP1+POP`, etc.).
   - **Zero-GC Systems Engineering in Silk:** Explicit `Allocator` / arena & slab pooling, flat open-addressed `SlotStore` / `AccessList` / `UndoLog`, custom 4-limb `u64` `U256` with fast 64-bit / 1-limb paths & Knuth D division, raw pointer / slice hot loops (`native-pointer-boundary.md`), and Silk `--release` (`--optimization speed`) + optional `Plan.functionOrder` / PGO!
   - **All Hardforks:** `Frontier` through `Osaka` (EIP-1559, EIP-2929, EIP-3529, EIP-3855 PUSH0, EIP-3860, EIP-4844 BLOBHASH/BLOBBASEFEE, EIP-1153 TLOAD/TSTORE, EIP-5656 MCOPY, EIP-6780 SELFDESTRUCT, EIP-7702 Set Code, EIP-7623 calldata floor, EIP-7823/7825/7883/7939 CLZ/7951 P256VERIFY).
   - **All Precompiles:** `0x01..0x11` & `0x100` (P256VERIFY).

2. **CLI Contract (`guillotine-silk-bench`):**
   Must match `/tmp/bins/guillotine-compare` exactly so `evmts/evm-hillclimb` and `scripts/compare.py` can run it directly:
   ```
   guillotine-silk-bench --workload <path.json> --engine guillotine-silk --mode <cold|warm> --warmup <N> --min-samples <N> --max-samples <N> --target-ms <N>
   ```
   Outputs a single JSON line with:
   `{"status":"ok","engine":"guillotine-silk","workload":"...","mode":"...","success":true,"gas_used":12345,"output_hex":"0x...","samples":N,"median_ns":1234,"mean_ns":1234,"min_ns":1200,"p95_ns":1300}`

## Four Milestones (Commit & Push to `main` via `jj` after EACH milestone!)

1. **Milestone 1:** Complete Silk Guillotine EVM (`U256`, Tier 0, Tier 1, State/Journal/AccessList, MPT/RLP, all hardforks Frontier..Osaka, all precompiles) + unit tests passing on Cloudflare via `./scripts/cf_run.sh`.
2. **Milestone 2:** Parallel `guillotine-silk-eest` runner passing **66,652 / 66,652** EEST `tests@v21.0.3` Frontier..Osaka cases on Cloudflare (both adaptive and forced Tier 1 / Tier 0!).
3. **Milestone 3:** `guillotine-silk-bench` CLI verified at **90 / 90 exact parity** (45 cold + 45 warm, 0 diffs on `success`, `gas_used`, `output_hex`) against Zig `/tmp/bins/guillotine-compare` on Cloudflare.
4. **Milestone 4:** Aggressive Silk performance optimization (bytecode fusion, hot-loop tuning, pointer/slab reuse, `--release` / codegen tuning) with verified before/after Cloudflare timings in `BENCHMARKS.md` and `README.md`.
