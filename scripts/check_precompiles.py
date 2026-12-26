"""Check the native precompiles against the Zig guillotine-compare runner.

    NEED_BENCH=1 ./scripts/cf_run.sh './scripts/build.sh && python3 scripts/check_precompiles.py'

`src/vm.silk` runs precompiles 0x02, 0x03, 0x05..0x11 and 0x100 through `h_precompile` in
build/libguillotine.so. Each case calls that function with the fork numbers from `src/state.silk`,
then has a small contract STATICCALL the same precompile in the Zig runner. Success, gas and output
must agree with ample gas, with the exact fee and with one gas less. Most cases also carry the exact
output or failure that their EIP requires, so an error shared by both sides fails there too.

The last section feeds each check wrong data and requires a rejection. The digest covers every
result and no timing, so equal digests mean equal behavior.

GUILLOTINE_LIB, ZIG_RUNNER and WORKLOADS override the container paths. `--peer ENGINE=PATH` puts
another runner with the same command line through every case, for example
`--peer guillotine-silk=build/guillotine-silk-bench` for the complete Silk interpreter.
"""

import argparse
from collections import Counter
import ctypes
from ctypes import byref, c_char_p, c_int, c_int64, c_size_t, c_void_p
from functools import cache
import hashlib
from itertools import count
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from compare import KEYS, ZIG, run

ROOT = Path(__file__).resolve().parent.parent
RUNNER = os.getenv("ZIG_RUNNER", ZIG)
WORKLOADS = Path(os.getenv("WORKLOADS", "/tmp/workloads"))
FORKS = {k: int(v) for k, v in re.findall(
    r"pub const ([A-Z]+): u32 = (\d+)", (ROOT / "src/state.silk").read_text())}
# The forks the Silk benchmark runner accepts.
MODERN = set(re.findall(r'bytesEq\(forkName, "(\w+)"\)', (ROOT / "src/bench.silk").read_text()))
# Each fork that added or repriced a precompile, with the families whose old fees it changed.
CHANGES = {"BYZANTIUM": set(), "ISTANBUL": {"bnadd", "bnmul", "bnpairing"},  # EIP-1108
           "BERLIN": {"modexp"}, "CANCUN": set(), "PRAGUE": set(), "OSAKA": {"modexp"}}  # EIP-2565, 7883
LIMIT = 1 << 24  # EIP-7825's transaction cap
AMPLE = 12_000_000  # under 63/64 of what the transaction has left, so a call can forward all of it

BN_P = 0x30644e72e131a029b85045b68181585d97816a916871ca8d3c208c16d87cfd47
BN_N = 0x30644e72e131a029b85045b68181585d2833e84879b9709143e1f593f0000001
BLS_P = int("1a0111ea397fe69a4b1ba7b6434bacd764774b84f38512bf6730d2a0f6b0f624"
            "1eabfffeb153ffffb9feffffffffaaab", 16)
BLS_R = 0x73eda753299d7d483339d80809a1d80553bda402fffe5bfeffffffff00000001
P256_P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
P256_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551


@cache
def load():
    # Without this the library's constructor re-executes the interpreter to raise the stack limit.
    os.environ["GUILLOTINE_SILK_STACK"] = "1"
    lib = ctypes.CDLL(os.getenv("GUILLOTINE_LIB", str(ROOT / "build/libguillotine.so")))
    lib.h_precompile.argtypes = [c_int, c_int, c_char_p, c_size_t, c_void_p, c_void_p, c_void_p]
    lib.h_ecrecover.argtypes = [c_char_p, c_int, c_char_p, c_char_p, c_char_p]
    for name, args in [("h_json_read", [c_char_p]), ("h_json_root", [c_void_p]),
                       ("h_get", [c_void_p, c_char_p, c_size_t]), ("h_str", [c_void_p, c_void_p])]:
        getattr(lib, name).argtypes = args
        getattr(lib, name).restype = c_void_p
    lib.h_json_free.argtypes = [c_void_p]
    lib.h_json_free.restype = None
    lib.h_kind.argtypes = [c_void_p]
    return lib


def silk(fork, ident, data, gas):
    """(success, gas used, output) from the native library."""
    left, out, size = c_int64(gas), c_void_p(), c_size_t()
    ok = load().h_precompile(FORKS[fork], ident, data, len(data), byref(left), byref(out), byref(size))
    return ok == 1, gas - left.value, ctypes.string_at(out, size.value)


def field(path, *keys):
    """A string member of a workload file, read by the parser that the Silk runner uses."""
    lib = load()
    doc = lib.h_json_read(os.fsencode(path))
    if not doc:
        raise ValueError(f"unreadable workload {path}")
    try:
        value = lib.h_json_root(doc)
        for key in keys:
            raw = key.encode()
            value = lib.h_get(value, raw, len(raw))
            if not value:
                raise ValueError(f"missing {key} in {path}")
        if lib.h_kind(value) != 1:
            raise ValueError(f"expected string at {keys} in {path}")
        size = c_size_t()
        return ctypes.string_at(lib.h_str(value, byref(size)), size.value).decode()
    finally:
        lib.h_json_free(doc)



class Zig:
    """Runs contracts and calldata through guillotine-compare, and through each peer."""

    def __init__(self, folder, peers):
        self.path, self.peers = Path(folder) / "case.json", peers

    def row(self, fork, code, data, mode="cold", **tx):
        zero, caller, target = "0x" + "00" * 20, "0x" + "11" * 20, "0x" + "22" * 20
        self.path.write_text(json.dumps({
            "name": "precompile_case", "category": "precompile", "hardfork": fork,
            "block": {"number": "0x1", "timestamp": "0x1", "coinbase": zero, "basefee": "0x0",
                      "prevrandao": "0x" + "00" * 32, "gas_limit": hex(LIMIT), "chain_id": "0x1"},
            "accounts": [{"address": caller, "balance": "0x0", "nonce": 0, "code": "0x", "storage": []},
                         {"address": target, "balance": "0x0", "nonce": 1, "code": "0x" + code.hex(),
                          "storage": []}],
            "tx": {"caller": caller, "to": target, "value": "0x0", "input": "0x" + data.hex(),
                   "gas_limit": hex(LIMIT), "gas_price": "0x0", "nonce": 0, "access_list": []} | tx}))
        want = run(RUNNER, "guillotine", self.path, mode)
        for engine, binary in self.peers if fork in MODERN else ():
            got = run(binary, engine, self.path, mode)
            if any(got[k] != want[k] for k in KEYS):
                raise ValueError(f"{engine} disagrees with guillotine: {got} {want}")
        return bytes.fromhex(want["output_hex"][2:])

    def call(self, fork, ident, data, gas):
        """(success, gas used, output) of a STATICCALL to precompile `ident`."""
        out = self.row(fork, bytes.fromhex(
            "363d3d37" "5a" "3d3d363d" f"61{ident:04x}" f"67{gas:016x}" "fa" "5a"  # g0, ok, g1
            "90600052" "90036020" "52" "3d600060403e" "3d6040016000f3"), data)  # ok | g0 - g1 | output
        ok, spent = (int.from_bytes(out[i:i + 32]) for i in (0, 32))
        # The fee is what remains after five 2-gas opcodes, two PUSHes and a call to a warm address.
        return ok == 1, spent - 5 * 2 - 2 * 3 - (100 if FORKS[fork] >= FORKS["BERLIN"] else 700), out[64:]

    def keccak(self, data):
        return self.row("OSAKA", bytes.fromhex("365f5f37" "365f20" "5f52" "60205ff3"), data)


def words(*values, size=32):
    return b"".join(v.to_bytes(size) for v in values)


def modexp(b, e, m, lengths=None):
    return words(*(lengths or map(len, (b, e, m)))) + b + e + m


def twist_point(p, b0, b1):
    """A point on y^2 = x^3 + b over Fp2 with a small x. These are outside the r-order subgroup."""
    def root(n):
        r = pow(n, (p + 1) // 4, p)
        return r if r * r % p == n % p else None
    for x in count(1):
        a = (x ** 3 + b0) % p
        norm = root(a * a + b1 * b1)
        if norm is None:
            continue
        half = pow(2, -1, p)
        y0 = root((a + norm) * half % p) or root((a - norm) * half % p)
        return x, y0, b1 * pow(2 * y0, -1, p) % p


def flip(data, at, bit=1):
    at %= len(data)
    return data[:at] + bytes([data[at] ^ bit]) + data[at + 1:]


def cases(fork, seen):
    """The (name, id, input, outcome) rows whose precompile is active on `fork`."""
    for row in every_case(FORKS[fork] >= FORKS["OSAKA"], seen):
        ident = row[1]
        first = ("OSAKA" if ident == 256 else "PRAGUE" if ident > 10 else "CANCUN" if ident == 10
                 else "ISTANBUL" if ident == 9 else "BYZANTIUM")
        if FORKS[fork] >= FORKS[first]:
            yield row


def every_case(osaka, seen):
    """The outcome is the exact output, True for any output, or False for failure."""
    text = bytes(range(256)) * 4
    for n in (0, 1, 31, 32, 33, 55, 56, 64, 65, 1000):
        yield f"sha256/{n}", 2, text[:n], hashlib.sha256(text[:n]).digest()
        yield f"ripemd160/{n}", 3, text[:n], True

    # EIP-198's Fermat example, then zero lengths, padding and the EIP-7823 size limit.
    prime = 2 ** 256 - 2 ** 32 - 977
    yield "modexp/fermat", 5, modexp(b"\3", words(prime - 1), words(prime)), words(1)
    yield "modexp/no-input", 5, b"", b""
    yield "modexp/exponent-only", 5, modexp(b"", words(5), b""), b""
    yield "modexp/zero-modulus", 5, modexp(b"\3", b"\2", bytes(3)), bytes(3)
    yield "modexp/modulus-one", 5, modexp(b"\3", b"\2", b"\1"), b"\0"
    yield "modexp/zero-exponent", 5, modexp(b"\3", b"", b"\7"), b"\1"
    yield "modexp/zero-to-zero", 5, modexp(b"", b"", b"\7"), b"\1"
    yield "modexp/even", 5, modexp(b"\3", b"\5", b"\0\x10"), words(3 ** 5 % 16, size=2)
    yield "modexp/padded-modulus", 5, modexp(b"\3", b"\2", b"\7", (1, 1, 2)), words(9 % 0x700, size=2)
    yield "modexp/missing-modulus", 5, modexp(b"\3", b"\2", b"", (1, 1, 4)), bytes(4)
    yield "modexp/long-exponent", 5, modexp(b"\2", b"\1" + bytes(32), b"\xfb"), words(
        pow(2, 1 << 256, 251), size=1)
    yield "modexp/zero-head", 5, modexp(b"\2", bytes(32) + b"\5", b"\xfb"), b"\x20"
    big = b"\xff" * 1024
    yield "modexp/1024", 5, modexp(big, b"\3", big[:-1] + b"\xfd"), words(8, size=1024)
    yield "modexp/1025", 5, modexp(b"\2", b"\3", b"\xff" * 1025), not osaka and words(8, size=1025)
    yield "modexp/huge-length", 5, modexp(b"", b"", b"", (1 << 64, 1, 1)), False
    yield "modexp/fee-over-gas", 5, modexp(b"", b"", b"", (1, 1 << 32, 1)), False

    g, neg = words(1, 2), words(1, BN_P - 2)
    yield "bnadd/no-input", 6, b"", bytes(64)
    yield "bnadd/identity", 6, g, g
    yield "bnadd/double", 6, g + g, True
    yield "bnadd/inverse", 6, g + neg, bytes(64)
    yield "bnadd/trailing-bytes", 6, g + neg + b"\xff" * 32, bytes(64)
    yield "bnadd/off-curve", 6, words(1, 1) + g, False
    yield "bnadd/unreduced", 6, words(1 + BN_P, 2) + g, False
    for name, k, want in [("zero", 0, bytes(64)), ("one", 1, g), ("two", 2, True), ("minus-one", BN_N - 1, neg),
                          ("order", BN_N, bytes(64)), ("unreduced", BN_N + 1, g), ("max", 2 ** 256 - 1, True)]:
        yield f"bnmul/{name}", 7, g + words(k), want
    yield "bnmul/short", 7, g, bytes(64)
    yield "bnmul/off-curve", 7, words(1, 1, 1), False
    x, y0, y1 = twist_point(BN_P, *(3 * c * pow(82, -1, BN_P) % BN_P for c in (9, -1)))
    yield "bnpairing/workload", 8, seen[8], words(1)
    yield "bnpairing/no-input", 8, b"", words(1)
    yield "bnpairing/one-pair", 8, seen[8][:192], words(0)
    yield "bnpairing/infinity", 8, bytes(64) + seen[8][64:192], words(1)
    yield "bnpairing/off-curve", 8, flip(seen[8], 63), False
    yield "bnpairing/outside-subgroup", 8, g + words(0, x, y1, y0), False
    yield "bnpairing/length", 8, seen[8][:-1], False

    # EIP-152: BLAKE2b-512 of "abc" is one 12-round call on the parameterized initial state.
    iv = [0x6a09e667f3bcc908 ^ 0x01010040, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1,
          0x510e527fade682d1, 0x9b05688c2b3e6c1f, 0x1f83d9abfb41bd6b, 0x5be0cd19137e2179]
    state = b"".join(v.to_bytes(8, "little") for v in iv) + b"abc".ljust(128, b"\0") + b"\3" + bytes(15)
    yield "blake2f/abc", 9, words(12, size=4) + state + b"\1", hashlib.blake2b(b"abc").digest()
    for rounds in (0, 1, 11):
        yield f"blake2f/rounds-{rounds}", 9, words(rounds, size=4) + state + b"\0", True
    yield "blake2f/fee-over-gas", 9, b"\xff" * 4 + state + b"\1", False
    yield "blake2f/final-flag", 9, words(12, size=4) + state + b"\2", False
    yield "blake2f/short", 9, words(12, size=4) + state, False
    yield "blake2f/long", 9, words(12, size=4) + state + b"\1\0", False

    # The commitment to the zero polynomial opens to zero everywhere with a proof at infinity.
    infinity = b"\xc0" + bytes(47)
    tag = b"\1" + hashlib.sha256(infinity).digest()[1:]
    done = words(4096, BLS_R)
    yield "kzg/workload", 10, seen[10], done
    yield "kzg/zero-polynomial", 10, tag + words(5, 0) + infinity * 2, done
    yield "kzg/wrong-value", 10, tag + words(5, 1) + infinity * 2, False
    yield "kzg/unreduced-point", 10, tag + words(BLS_R, 0) + infinity * 2, False
    yield "kzg/version", 10, flip(seen[10], 0), False
    yield "kzg/proof", 10, flip(seen[10], -1), False
    yield "kzg/short", 10, seen[10][:-1], False

    # BLS12-381 points come from the map-to-curve precompiles, which are compared as well.
    def minus(point):
        half = len(point) // 2
        return point[:half] + b"".join(words(-int.from_bytes(point[i:i + 64]) % BLS_P, size=64)
                                       for i in range(half, len(point), 64))
    fp = [words(v, size=64) for v in (0, 1, 2, BLS_P - 1, BLS_P)]
    p, q = silk("OSAKA", 16, fp[1], AMPLE)[2], silk("OSAKA", 17, fp[1] + fp[2], AMPLE)[2]
    x, y0, y1 = twist_point(BLS_P, 4, 4)
    stray1, stray2 = words(0, 2, size=64), words(x, 0, y0, y1, size=64)
    one, zero = words(1), words(0)
    for add, msm, point, stray, what in [(11, 12, p, stray1, "g1"), (13, 14, q, stray2, "g2")]:
        none = bytes(len(point))
        yield f"{what}add/infinity", add, point + none, point
        yield f"{what}add/inverse", add, point + minus(point), none
        yield f"{what}add/double", add, point * 2, True
        yield f"{what}add/outside-subgroup", add, stray + none, stray
        yield f"{what}add/off-curve", add, flip(point, -1) + none, False
        yield f"{what}add/padding", add, flip(point, 0) + none, False
        yield f"{what}add/unreduced", add, fp[4] + bytes(2 * len(point) - 64), False
        yield f"{what}add/length", add, (point * 2)[:-1], False
        yield f"{what}msm/one", msm, point + one, point
        yield f"{what}msm/order", msm, point + words(BLS_R), none
        yield f"{what}msm/unreduced", msm, point + words(BLS_R + 1), point
        yield f"{what}msm/cancel", msm, point + words(7) + minus(point) + words(7), none
        yield f"{what}msm/outside-subgroup", msm, stray + one, False
        yield f"{what}msm/no-input", msm, b"", False
        yield f"{what}msm/length", msm, point + one[:-1], False
        # EIP-2537 lists 128 discounts per group, the same on every fork. Later sizes reuse the last one.
        for k in range(1, 130) if osaka else ():
            yield f"{what}msm/discount-{k}", msm, (none + zero) * k, none
    yield "blspairing/cancel", 15, p + q + minus(p) + q, one
    yield "blspairing/one-pair", 15, p + q, zero
    yield "blspairing/infinity", 15, bytes(128) + q, one
    yield "blspairing/g1-outside-subgroup", 15, stray1 + q, False
    yield "blspairing/g2-outside-subgroup", 15, p + stray2, False
    yield "blspairing/no-input", 15, b"", False
    yield "blspairing/length", 15, (p + q)[:-1], False
    for i, v in enumerate(fp):
        yield f"mapfp/{i}", 16, v, i < 4
        yield f"mapfp2/{i}", 17, fp[1] + v, i < 4
    yield "mapfp/padding", 16, flip(fp[1], 0), False
    yield "mapfp/length", 16, fp[1][:-1], False
    yield "mapfp2/length", 17, fp[1], False

    # EIP-7951 fails open: an invalid signature costs the fee and returns nothing.
    digest, r, s, key = seen[256][:32], seen[256][32:64], seen[256][64:96], seen[256][96:]
    yield "p256/workload", 256, seen[256], one
    yield "p256/high-s", 256, digest + r + words(P256_N - int.from_bytes(s)) + key, one
    yield "p256/digest", 256, flip(digest, 0) + r + s + key, b""
    yield "p256/zero-r", 256, digest + zero + s + key, b""
    yield "p256/order-s", 256, digest + r + words(P256_N) + key, b""
    yield "p256/off-curve", 256, digest + r + s + flip(key, -1), b""
    yield "p256/unreduced-key", 256, digest + r + s + words(P256_P) + key[32:], b""
    yield "p256/no-input", 256, b"", b""
    yield "p256/long", 256, seen[256] + b"\0", b""


def revision(sha):
    """The runner must come from the revision scripts/fixtures.sh pins, when its bundle records one."""
    pin = re.search(r"^ *rev=([0-9a-f]{40})$", (ROOT / "scripts/fixtures.sh").read_text(), re.M)[1]
    if not sha.exists():
        return f"unrecorded (fixtures.sh pins {pin})"
    got = sha.read_text().strip()
    if got != pin:
        raise ValueError(f"zig runner is {got}, fixtures.sh pins {pin}")
    return got


def check_workloads(files):
    """Reads the partner's workloads as Silk does and runs those that call a precompile directly."""
    seen = {}
    for path in files:
        if field(path, "hardfork") not in MODERN or not field(path, "name"):
            raise ValueError(f"the Silk runner rejects {path}")
        if not path.name.startswith("precompile_"):
            continue
        fork, ident = field(path, "hardfork"), int(field(path, "tx", "to"), 16)
        data = seen[ident] = bytes.fromhex(field(path, "tx", "input")[2:])
        if ident == 1:
            continue
        ok, used, out = silk(fork, ident, data, AMPLE)
        tokens = len(data) + 3 * sum(map(bool, data))
        gas = 21000 + 4 * tokens + used
        if fork in {"PRAGUE", "OSAKA", "AMSTERDAM"}:
            gas = max(gas, 21000 + 10 * tokens)  # EIP-7623
        for mode in ("cold", "warm"):
            row = run(RUNNER, "guillotine", path, mode)
            if [ok, gas, "0x" + out.hex()] != [row[k] for k in KEYS[1:]]:
                raise ValueError(f"{path.name} {mode}: silk {ok} {gas} {out.hex()}, zig {row}")
    return seen


def check_ecrecover(zig, valid):
    """Silk derives the address from the native library's public key, so compare that derivation."""
    head, r, s, top = valid[:64], valid[64:96], valid[96:], b"\xff" * 32
    for name, data in [("workload", valid), ("other-parity", flip(valid, 63, 7)),
                       ("zero-r", head + bytes(32) + s), ("zero-s", head + r + bytes(32)),
                       ("max-r", head + top + s), ("max-s", head + r + top)]:
        key = ctypes.create_string_buffer(64)
        ok = load().h_ecrecover(data[:32], data[63] - 27, data[64:96], data[96:], key)
        want = bytes(12) + zig.keccak(key.raw)[12:] if ok else b""
        got = zig.call("OSAKA", 1, data, AMPLE)
        if got != (True, 3000, want):
            raise ValueError(f"ecrecover/{name}: silk {want.hex()}, zig {got}")
        yield name


def rejects(what, reason, call):
    try:
        call()
    except (ValueError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "output", None) or ""
        text = str(error) + (detail.decode(errors="replace") if isinstance(detail, bytes) else detail)
        if reason not in text:
            raise ValueError(f"{what}: rejected for another reason: {text}") from error
        print(f"rejected {what}: {reason or type(error).__name__}")
        return
    raise ValueError(f"accepted {what}")


def compare_case(fork, name, ident, data, want, zig, faults, native=silk):
    first = ok, used, out = native(fork, ident, data, AMPLE)
    if ok != (want is not False) or (isinstance(want, bytes) and out != want):
        faults.append(f"{fork} {name}: silk {ok} {out.hex()}, required {want}")
    for gas in (AMPLE, used, used - 1) if ok else (AMPLE,):
        if gas < 0:
            continue
        a = first if gas == AMPLE else native(fork, ident, data, gas)
        b = zig.call(fork, ident, data, gas)
        if a != b:
            faults.append(f"{fork} {name} gas {gas}: silk {a}, zig {b}")
        if a[0] != (ok and gas >= used):
            faults.append(f"{fork} {name} gas {gas}: fee {used} is not the boundary")
        yield gas, a, b


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--peer", action="append", default=[], metavar="ENGINE=PATH")
    peers = [p.split("=", 1) for p in parser.parse_args().peer]
    os.environ.update(SAMPLES="1", WARMUP="0")
    print("zig runner", revision(Path(RUNNER).with_name("guillotine.sha")))
    files = sorted(p for p in WORKLOADS.glob("[!.]*.json") if p.name != "manifest.json")
    if len(files) != 45:
        raise SystemExit(f"expected 45 workloads, found {len(files)}")
    seen = check_workloads(files)
    print(f"{len(files)} workloads readable, {len(seen) - 1} direct precompile calls agree, cold and warm")

    with tempfile.TemporaryDirectory() as folder:
        zig = Zig(folder, peers)
        print("ecrecover agrees:", ", ".join(check_ecrecover(zig, seen[1])))
        digest, tally, faults, ample = hashlib.sha256(), Counter(), [], {}
        for fork in CHANGES:
            for name, ident, data, want in cases(fork, seen):
                for gas, a, b in compare_case(fork, name, ident, data, want, zig, faults):
                    if gas == AMPLE:
                        ample[fork, name] = b
                    tally[fork, "ok" if a[0] else "failed"] += 1
                    digest.update(json.dumps([fork, name, gas, a[0], a[1], a[2].hex()]).encode() + b"\n")
        for fork in CHANGES:
            print(f"{fork}: {tally[fork, 'ok']} successful and {tally[fork, 'failed']} failed calls compared")

        # Drift: a library on an older fork's rules must not pass as the runner's fork.
        for old, new in zip(CHANGES, list(CHANGES)[1:]):
            drift = Counter(name.split("/")[0] for name, ident, data, _ in cases(old, seen)
                            if silk(old, ident, data, AMPLE) != ample[new, name])
            print(f"silk {old} against zig {new}: {drift.total()} differences", *drift)
            if set(drift) != CHANGES[new]:
                faults.append(f"drift from {old} to {new}")
        for ident in sorted(seen.keys() - {1}):
            data = seen[ident]
            if silk("OSAKA", ident, flip(data, -1), AMPLE) == zig.call("OSAKA", ident, data, AMPLE):
                faults.append(f"one changed bit is invisible to precompile {ident}")
        print(f"one changed input bit detected for {len(seen) - 1} precompiles")

        stale = Path(folder) / "guillotine.sha"
        stale.write_text("0" * 40 + "\n")
        rejects("stale runner revision", "fixtures.sh pins", lambda: revision(stale))
        rejects("unknown fork", "unsupported_hardfork", lambda: zig.row("FUTURE", b"", b""))
        rejects("failed transaction", '"status":"failed"', lambda: zig.row("OSAKA", b"\xfe", b""))
        rejects("odd-length calldata", "", lambda: zig.row("OSAKA", b"", b"", input="0x123"))
        torn = Path(folder) / "torn.json"
        torn.write_bytes(files[0].read_bytes()[:-9])
        rejects("torn workload", "unreadable", lambda: field(torn, "name"))
        torn.write_text('{"tx": {"to": null}}')
        rejects("missing key", "missing input", lambda: field(torn, "tx", "input"))
        rejects("non-string field", "expected string", lambda: field(torn, "tx", "to"))
    for fault in faults:
        print("FAIL", fault)
    print("digest", digest.hexdigest())
    print(f"{sum(tally.values())} calls, {len(faults)} mismatches")
    return bool(faults)


if __name__ == "__main__":
    raise SystemExit(main())
