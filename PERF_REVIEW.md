# Silk interpreter performance audit

## What the benchmark measures

The 45-workload comparison checks success, settled gas and every output byte. EEST separately
checks exceptions, state roots and log hashes. Keep these claims separate. The 214-workload
fleet scores use a different mix and cannot be inferred from this suite.

Silk times `bench.call`, including execution, refunds and the calldata floor. Both modes load
accounts, derive code hashes, prepare access lists and charge intrinsic gas before timing. Cold
drops schedules between samples but retains process scratch, arena pages and crypto setup.
Warm also precompiles touched contracts outside the timer. In the local Zig runner source,
cold starts the clock before `initInPlace`, warm times `simulate` on an existing machine.
That asymmetry favors Silk on short cold calls. The archived Zig binary's exact source revision
was not independently established. Compare paired medians and report regressions as well as
wins. The harness uses a fixed runner order on shared CPUs and Zig can cap warmups.

## Consensus and safety boundaries

- **Schedule identity.** The original warm import trusted the address alone. The new import
  checks fork, length and code hash. Within a world, code installation invalidates the owner's
  schedule and rollback restores code, schedule and heat together. Fusion is fixed on for every
  schedule. Tracing individual opcodes forces Tier 0. Any future switchable fusion policy must
  join the cache key.
- **Entry proofs.** A jump to a fresh byte offset requires a JUMPDEST and a PUSH-data proof.
  Sequential arrivals already prove instruction boundaries. Offset zero has its own entry field,
  so an ordinary first instruction cannot become a legal jump target. Sparse visit counts survive
  conversion to the dense map. The third visit promotes before charging the target.
- **Stack and gas.** The original analyzer already saturated need and growth. The new header
  computes both in signed 64-bit arithmetic, including temporary fusion peaks. An impossible
  interval gets minimum 1,025 and span zero. Unsigned subtraction then rejects every legal
  entry height. Tests include 49,152 POPs, the 65,536-byte Tier 0 fallback, and DUP at depth
  1,024. The 20-bit gas field closes above 900,000 before another opcode or fusion can overflow it.
- **Raw memory.** The mapped stack has 1,050,688 words. Even 1,025 frames of 1,024 words plus
  one private sentinel each fit. Tier 1 spills before slow calls and demotion. Fixed-width loads
  expand all 32 bytes before reading the high limb. Region items never move during recursion.
  Each instruction consumes at most one header and one handler per byte, with payload words
  paid for by PUSH data and at most one link per region. The capacity check is a postcondition,
  so changes to emission widths need a fresh bound.
- **State.** Silk already unified current, original, transient and warmth fields per slot.
  The memo verifies the address and all 256 key bits. Arena pointers remain valid across
  rehash and rollback. Process scratch and trace state require process isolation. The opaque
  native KZG settings buffer remains tied to the pinned library ABI.

## Measurement and dispatch

Silk specializes the recursive VM on a static observation flag. The sample loop calls only the
plain specialization. The release symbol table shows two distinct `runT1` bodies. Profile timing ends before counters are allocated. A scheduled replay
counts actual dispatches (including headers and links), promotions, proofs and precompile
entries. Compilation time measures emission in the observed replay. A Tier 0 replay counts
logical opcodes and transaction-wide trigrams even when a batched guard fails. Both must match
the uninstrumented result. The top twenty lists are rankings, so their sums can be partial.

The original tight loops took 1.5–3.3 times Zig's time. Four local limbs now carry the top
word, and deeper reads use scalar limbs. Register allocation and load merging remain LLVM
decisions. Silk still uses a central switch, unlike the C++ and C tail-call handlers. Wide
products and variable division still cross function boundaries. The new constant DIV handler
stores a normalized divisor and reciprocal in the schedule. See [BENCHMARKS.md](BENCHMARKS.md)
for paired measurements.
