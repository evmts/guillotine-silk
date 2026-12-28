"""Adverse workloads for the flight recorder, in the project's own workload JSON format.
usage: synth.py OUT_DIR"""
import json
import sys
from pathlib import Path

OPS = dict(STOP=0, ADD=1, MUL=2, SUB=3, LT=0x10, ISZERO=0x15, KECCAK=0x20, GAS=0x5a, POP=0x50, MLOAD=0x51, MSTORE=0x52,
           JUMP=0x56, JUMPI=0x57, DUP1=0x80, DUP2=0x81, SWAP1=0x90, SWAP2=0x91, LOG0=0xa0, CALL=0xf1, RETURN=0xf3)
ME, CHILD = "0x" + "cc" * 20, "0x" + "dd" * 20


def asm(*parts):
    """Integers become shortest PUSHes; ("@", name) a label; ("to", name) a PUSH2 of a label."""
    out, labels, holes = bytearray(), {}, []
    for p in parts:
        if isinstance(p, int):
            raw = p.to_bytes(max(1, (p.bit_length() + 7) // 8), "big")
            out += bytes([0x5f + len(raw)]) + raw
        elif isinstance(p, tuple) and p[0] == "@":
            labels[p[1]] = len(out)
            out.append(0x5b)
        elif isinstance(p, tuple):
            out.append(0x61)
            holes.append((len(out), p[1]))
            out += b"\0\0"
        else:
            out.append(OPS[p])
    for at, name in holes:
        out[at:at + 2] = labels[name].to_bytes(2, "big")
    return "0x" + out.hex()


def loop(n, tag="top"):
    """Counts n down to zero and leaves zero on the stack."""
    return [n, ("@", tag), 1, "SWAP1", "SUB", "DUP1", ("to", tag), "JUMPI"]


def give():  # return the top word
    return [0, "MSTORE", 32, 0, "RETURN"]


CASES = {
    # Every event digests a 1,000-word stack.
    "deep_stack": [asm(*range(1, 1001), *loop(100_000), "STOP")],
    # 36 KB with no shared event inside the frame.
    "straight_line": [asm(1, *([7, "MUL", 3, "ADD"] * 6000), *give())],
    # Memory written first is read only after 500,000 iterations.
    "late_memory": [asm(0x1234, 64, "MSTORE", *loop(500_000), 64, "MLOAD", "ADD", *give())],
    # Never terminates by itself.
    "out_of_gas": [asm(0, ("@", "a"), 1, "ADD", ("to", "a"), "JUMP")],
    # The parent writes, calls a long-running child, then reads its own memory.
    "parent_memory": [asm(0x1234, 64, "MSTORE", 0, 0, 0, 0, 0, int(CHILD, 16), "GAS", "CALL", 64, "MLOAD", "ADD", *give()),
                      asm(*loop(200_000), "STOP")],
    # A new segment opens between the bad write and a long child call.
    "parent_boundary": [asm(0x1234, 64, "MSTORE", ("@", "boundary"), 0, 0, 0, 0, 0, int(CHILD, 16), "GAS", "CALL", 64, "MLOAD", "ADD", *give()),
                        asm(*loop(200_000), "STOP")],
    # Memory reaches nothing but a log.
    "log_only": [asm(0x1234, 64, "MSTORE", *loop(50_000), 96, 0, "LOG0", "STOP")],
}


def workload(name, codes):
    accounts = [{"address": "0x" + "11" * 20, "balance": "0x" + "7" + "f" * 63, "nonce": 0, "code": "0x", "storage": []}]
    accounts += [{"address": a, "balance": "0x0", "nonce": 1, "code": c, "storage": []} for a, c in zip((ME, CHILD), codes)]
    zero = "0x" + "0" * 64
    return {"name": name, "hardfork": "OSAKA",
            "block": {"number": "0x1", "timestamp": "0x1", "coinbase": "0x" + "00" * 20, "basefee": "0x0", "prevrandao": zero,
                      "gas_limit": "0x7fffffffffffffff", "chain_id": "0x1"},
            "accounts": accounts,
            "tx": {"caller": "0x" + "11" * 20, "to": ME, "value": "0x0", "input": "0x", "gas_limit": "0x2000000",
                   "gas_price": "0x0", "nonce": 0, "access_list": []}}


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name, codes in CASES.items():
        (out / (name + ".json")).write_text(json.dumps(workload(name, codes)))
