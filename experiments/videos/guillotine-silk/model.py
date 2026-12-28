"""A small model of guillotine-silk's tier policy, for bytecode that uses the opcodes below.

Written from src/vm.silk (runT0, visit, runT1, execute) and src/analysis.silk (region) at the
pinned commit. It is a reading aid, not the engine: it predicts which schedule items the analyzer
emits and how many dispatches each tier makes. Gas and output are checked against EthereumJS.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
JUMPDEST, JUMPI, PUSH1 = 0x5B, 0x57, 0x60
COST = {0x01: 3, 0x11: 3, 0x52: 3, 0x57: 10, 0x5B: 1, 0x60: 3, 0x80: 3, 0xF3: 0}
SHAPE = {0x01: (2, 1), 0x11: (2, 1), 0x52: (2, 0), 0x57: (2, 0), 0x5B: (0, 0), 0x60: (0, 1),
         0x80: (1, 2), 0xF3: (2, 0)}
NAMES = {0x01: "ADD", 0x11: "GT", 0x52: "MSTORE", 0x57: "JUMPI", 0x5B: "JUMPDEST",
         0x60: "PUSH1", 0x80: "DUP1", 0xF3: "RETURN"}
BIN_INDEX = {0x01: 0, 0x11: 8}
WORD = 1 << 256


def code_of(name):
    load = json.loads((HERE / "examples" / f"{name}.json").read_text())
    return bytes.fromhex(load["accounts"][0]["code"][2:])


def region(code, start, eager=False):
    """The items `analysis.region` emits from `start`, as dicts. BEGIN items gain gas/need/peak."""
    items, block, pc, at = [], None, start, {}

    def emit(name, a=0, b=0, ops=()):
        items.append({"h": name, "a": a, "b": b, "ops": list(ops)})

    def open_block():
        nonlocal block
        if block is None:
            block = {"h": "BEGIN", "need": 0, "peak": 0, "delta": 0, "gas": 0, "ops": []}
            items.append(block)

    def use(op):
        pops, pushes = SHAPE[op]
        block["need"] = max(block["need"], pops - block["delta"])
        block["delta"] += pushes - pops
        block["peak"] = max(block["peak"], block["delta"])
        block["gas"] += COST[op]

    while pc < len(code):
        op = code[pc]
        if op == JUMPDEST:
            if not eager and pc != start:
                block = None
                emit("FALL", b=pc)
                return items, at
            block = None
            open_block()
            at[pc] = len(items) - 1
            block["gas"] = 1
            block["ops"].append("JUMPDEST")
            pc += 1
            continue
        open_block()
        if op == PUSH1:
            imm, after = (code[pc + 1] if pc + 1 < len(code) else 0), code[pc + 2] if pc + 2 < len(code) else 0
            use(op)
            pc += 3
            pair = (f"PUSH1 {imm}", NAMES.get(after, "?"))
            if after == JUMPI:
                use(after)
                emit("PUSH+JUMPI", b=imm, ops=pair)
                block = None
            elif after in BIN_INDEX:
                use(after)
                emit("PUSH+" + NAMES[after], b=imm, ops=pair)
            elif after == 0x52:
                use(after)
                emit("PUSH+MSTORE", b=imm, ops=pair)
            else:
                pc -= 1
                emit("PUSH", b=imm, ops=pair[:1])
        elif op in (0x80, 0xF3):
            use(op)
            emit("DUPn" if op == 0x80 else "SLOW", a=1 if op == 0x80 else op, b=pc, ops=[NAMES[op]])
            pc += 1
            if op == 0xF3:
                if not eager:
                    break
                block = None
        else:
            raise ValueError(f"opcode 0x{op:02x} is outside this model")
    emit("STOP")
    return items, at


def run(code, mode="adaptive", gas=1_000_000 - 21_000):
    """Interprets `code` as a fresh account. Returns counts, gas and the tier of each event."""
    start_gas, stack, mem, pc = gas, [], {}, 0
    visits, compiled, log = {}, {}, []
    dispatches = {"T0": 0, "T1": 0}
    opcodes = 0
    if mode == "tier1":
        items, at = region(code, 0, eager=True)
        compiled = {0: (items, 0), **{d: (items, i) for d, i in at.items()}}

    def step(op, imm=0):
        nonlocal opcodes
        opcodes += 1
        if op == PUSH1:
            stack.append(imm)
        elif op == 0x01:
            stack.append((stack.pop() + stack.pop()) % WORD)
        elif op == 0x11:
            stack.append(int(stack.pop() > stack.pop()))
        elif op == 0x80:
            stack.append(stack[-1])
        elif op == 0x52:
            at = stack.pop()
            mem[at] = stack.pop()
            return 3  # one new word of memory
        return 0

    def tier1(items, ip):
        """Runs items until the frame returns; every taken jump here stays in the schedule."""
        nonlocal gas
        while True:
            it = items[ip]
            ip += 1
            dispatches["T1"] += 1
            if it["h"] == "BEGIN":
                gas -= it["gas"]
                if it["ops"]:
                    step(JUMPDEST)
                continue
            if it["h"] == "PUSH+JUMPI":
                nonlocal_ops(2)
                if stack.pop():
                    items, ip = compiled[it["b"]]
                continue
            for text in it["ops"]:
                name, _, imm = text.partition(" ")
                op = next(k for k, v in NAMES.items() if v == name)
                gas -= step(op, int(imm or 0))
                if op == 0xF3:
                    return mem[stack.pop()]

    def nonlocal_ops(n):
        nonlocal opcodes
        opcodes += n

    out = None
    if mode == "tier1":
        out = tier1(*compiled[0])
    while out is None:
        op = code[pc]
        if op == JUMPDEST and mode == "adaptive":
            visits[pc] = visits.get(pc, 0) + 1
            log.append({"pc": pc, "visit": visits[pc], "gas": gas, "stack": list(stack)})
            if visits[pc] == 3:
                items, _ = region(code, pc)
                compiled[pc] = (items, 0)
                out = tier1(items, 0)
                break
        dispatches["T0"] += 1
        gas -= COST[op]
        if op == PUSH1:
            step(op, (code[pc + 1] if pc + 1 < len(code) else 0))
            pc += 2
        elif op == JUMPI:
            opcodes += 1
            to, take = stack.pop(), stack.pop()
            pc = to if take else pc + 1
        elif op == 0xF3:
            opcodes += 1
            out = mem[stack.pop()]
        else:
            gas -= step(op)
            pc += 1
    return {"mode": mode, "opcodes": opcodes, "T0": dispatches["T0"], "T1": dispatches["T1"],
            "dispatches": sum(dispatches.values()), "gas": start_gas - gas, "out": out, "visits": log}


def is_jumpdest(code, target):
    """`isJumpdest` with its `backstep`: returns (valid, bytes inspected going back)."""
    if not 0 <= target < len(code) or code[target] != JUMPDEST:
        return False, 0
    at, looked = target, 0
    while at:
        for d in range(1, min(at, 32) + 1):
            looked += 1
            if 0x5F + d <= code[at - d] <= 0x7F:
                at -= d
                break
        else:
            break
    while at < target:
        at += code[at] - 0x5E if 0x60 <= code[at] <= 0x7F else 1
    return at == target, looked


if __name__ == "__main__":
    loop = code_of("loop")
    for item in region(loop, 2)[0]:
        print(item)
    for m in ("tier0", "adaptive", "tier1"):
        print({k: v for k, v in run(loop, m).items() if k != "visits"})
