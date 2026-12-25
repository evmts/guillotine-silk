# Silk compiler and toolchain notes from guillotine-silk

## Compiler build 11720-b28c078ec86d

The LLVM backend emits opaque pointers. Debian 12’s default Clang 14 rejects this bitcode
with “Opaque pointers are only supported in -opaque-pointers mode”. The Cloudflare script
selects Clang and LLD 19 for both the unit tests and release build.

Linking the native archives directly via `TargetSpec.linkFlags` with `-lcrypto`, `-lgmp`
and `-lstdc++` fails on Debian 12. Even with the host library search paths specified,
LLD rejects versioned GLIBC references from the host's shared libraries when linking
against Silk’s libc stubs. Reproduce with a target that links the host objects and the
libraries listed in `scripts/build.sh` directly using `silk build --backend=llvm -O3`.
Clang now resolves those dependencies when building `libguillotine.so`.

## Historical toolchain

Toolchain: `silk v0.1.0-dev.119+69cd26ea5991`, `x86_64-unknown-linux-gnu`, inside the Cloudflare
Container that `scripts/cf_run.sh` starts. No internal compiler error occurred while building this
project. Entries 1 and 2 are toolchain defects. Entries 3 to 5 are checker limits with a clean
spelling in valid Silk. Entries 6 and 7 are language gaps that shaped the design.

## 1. `SILK_PROFILE_GENERATE` cannot link: the bundled Clang has no profile runtime

`reference/compilation-profiles.md` (PROFILE-007) documents profile-guided optimization. The
instrumented build fails at link time for any package:

```sh
SILK_PROFILE_GENERATE=/tmp/prof silk build --release
```

```
ld.lld: error: cannot open /opt/silk/toolchains/0.1.0-dev.119+69cd26ea5991/lib/silk/llvm/lib/clang/23/lib/x86_64-unknown-linux-gnu/libclang_rt.profile.a: No such file or directory
clang: error: linker command failed with exit code 1
```

The toolchain archive ships its own Clang 23 without `libclang_rt.profile.a`. The system
compiler-rt is version 14 and writes a different profile format, so it is not a substitute.
Effect here: no PGO build. Not worked around.

## 2. `silk build` rejects `--cpu`

PROFILE-006 says "`--cpu native` asks the machine that runs the compiler". The command does not
accept the option:

```sh
silk build --release --cpu native
```

```
unknown option `--cpu`
```

`silk help build` lists no CPU option. Effect here: the executable targets baseline `x86-64`, so
BMI2 (`mulx`, `andn`) and ADX carry chains stay unused in the 256-bit arithmetic and Keccak.

## 3. An `if` expression does not take its integer type from the other operand (SEM0135)

A literal operand takes the type of the other operand (`sp - 2`), but literals inside a
parenthesised `if` default to `i32`:

```silk
fn drop(sp: usize, wide: bool) -> usize {
  return sp - (if wide { 3 } else { 2 })
}
```

```
error[SEM0135] Operator - does not accept (usize, i32)
```

A `match` whose arms are literals behaves the same way (`SEM0002`, "Integer literal 4294967295 is
outside the i32 range") when it initialises an untyped `let`. Spelling used here: bind the value
with a type first, `let drops: usize = if wide { 3 } else { 2 }`.

## 4. No two-phase borrow for a `Copy` field argument (OWN0011)

Already recorded for `self.method(self.copyField)` in `ts-silk/SILK_BUGS.md`. It also applies to
free functions:

```silk
setWarm(&mut w, w.origin)   // OWN0011: Reading `w.origin` while a borrow of it is still in use
```

Spelling used here: bind the argument first (`let origin = w.origin`).

## 5. Assignment through a call result (SEM0036)

Already recorded in `ts-silk/SILK_BUGS.md`. A function that returns `&mut T` cannot be the root of
an assignment, so a raw-pointer accessor cannot be written through in one expression:

```silk
mr(&mut handle).nonce = 1   // SEM0036: Assignment requires a writable binding, field, or indexed place
```

Spelling used here: `let a = mr(&mut handle)` then `a.nonce = 1`.

## 6. No 128-bit integer, add-with-carry or wide-division primitive

`silk.num.u64` has `multiplyHigh` but no `u128`, no carry-in/carry-out addition and no
128-by-64 division. `src/u256.silk` therefore builds carries from comparisons and replaces the
hardware 128-by-64 division with a reciprocal (`reciprocal`, `div2by1`). An intrinsic for each
would shorten the limb arithmetic and let the backend emit `adc` and `divq`.

## 7. `match` arm patterns accept literals only

PATT-024 states that pattern bounds are literals, not constants. The Tier 1 dispatch `match` in
`src/vm.silk` therefore repeats the numeric handler ids that `src/analysis.silk` names as
constants (`H_BEGIN`, `H_IMM`, ...). Each arm carries a comment with its name. Constant patterns
would remove the duplication.

## 8. `run` as a function name reports only "Expected identifier" (PAR0001)

```silk
fn run(code: &[u8]) -> i32 { return 0 }
```

```
error[PAR0001] Expected identifier
```

`run` is a keyword, so the rejection is correct. The message does not say that the name is
reserved.
