"""Find the first instruction where a --trace run and another EVM disagree.

Two commands, standard library only, no build needed:

  step_diff.py export WORKLOAD.json STATETEST.json
      Rewrite a benchmark workload as a state test, the input format that go-ethereum's
      `evm statetest` and revm's `revme statetest` share.

  step_diff.py diff LEFT RIGHT [--workload WORKLOAD.json] [--context N]
      Compare two step traces. Each side may be a guillotine-silk --trace file or an EIP-3155
      trace from either tool. The number encoding is detected per field. One side may be "-".

Compared on every step: pc, op, gas, depth, memSize and the whole stack. At the end: success,
output and, where both sides give enough to derive it, the transaction's gas. gasCost and refund
are not compared: --trace reports only the static charge, and the engines disagree about when a
refund appears and whether it is per frame. A wrong charge still shows in the next step's gas.

Exit status: 0 traces agree, 1 traces diverge, 2 input cannot be compared.
"""

import argparse
from collections import deque
import json
import sys

FORKS = {"CANCUN": "Cancun", "PRAGUE": "Prague", "OSAKA": "Osaka"}
FIELDS = ("pc", "op", "gas", "depth", "memSize", "stack")
TX_GAS_CAP = 1 << 24  # EIP-7825, Osaka
HALTS = {0x00, 0xF3, 0xFD, 0xFE, 0xFF}


class Unusable(Exception):
    pass


def num(v):
    """A JSON integer or a hexadecimal string, as src/json.silk reads them."""
    if type(v) is int:
        return v
    if isinstance(v, str):
        return int(v, 16) if v not in ("", "0x") else 0
    raise ValueError(f"not a number: {v!r}")


def word(v):
    return f"0x{num(v):064x}"


def byte_string(value):
    if not isinstance(value, str):
        raise Unusable("expected hexadecimal bytes")
    digits = value[2:] if value[:2].lower() == "0x" else value
    if any(c not in "0123456789abcdefABCDEF" for c in digits) or len(digits) % 2:
        raise Unusable("expected hexadecimal bytes")
    return bytes.fromhex(digits)


def call_costs(work):
    """Return intrinsic gas and the independent EIP-7623 floor for a benchmark call."""
    tx, fork = work["tx"], work["hardfork"]
    if fork not in FORKS or tx.get("to") in (None, "", "0x") or "input" not in tx:
        raise Unusable("cannot determine call gas from workload")
    data = byte_string(tx["input"])
    tokens = len(data) + 3 * (len(data) - data.count(0))
    intrinsic = 21000 + 4 * tokens
    entries = tx.get("access_list", [])
    if not isinstance(entries, list):
        raise Unusable("invalid access list")
    for entry in entries:
        if not isinstance(entry, dict) or "address" not in entry:
            raise Unusable("invalid access list entry")
        keys = entry.get("storageKeys", entry.get("storage_keys", []))
        if not isinstance(keys, list):
            raise Unusable("invalid access list storage keys")
        intrinsic += 2400 + 1900 * len(keys)
    return intrinsic, 0 if fork == "CANCUN" else 21000 + 10 * tokens


def delegated(fork, code):
    return fork in ("PRAGUE", "OSAKA") and len(code) == 23 and code.startswith(b"\xef\x01\x00")


# ---- export ----

def state_test(work):
    """The state test equivalent to `work`, or Unusable if a reference EVM would reject it."""
    if not isinstance(work, dict) or not {"name", "tx", "block", "accounts"} <= work.keys():
        raise Unusable("not a workload: name, tx, block and accounts are required")
    tx, block, fork = work["tx"], work["block"], work.get("hardfork")
    if fork not in FORKS:
        raise Unusable(f"unsupported hardfork {fork!r}")
    if num(block.get("chain_id", 0)) != 1:
        raise Unusable("state tests run on chain id 1")
    limit, price, value = (num(tx.get(k, 0)) for k in ("gas_limit", "gas_price", "value"))
    # The benchmark runner skips these checks. A reference EVM applies them and never starts.
    if fork == "OSAKA" and limit > TX_GAS_CAP:
        raise Unusable(f"gas limit {limit} is above the Osaka transaction cap {TX_GAS_CAP}")
    if tx.get("to") in (None, "", "0x"):
        raise Unusable("contract creation cannot be exported as a call")
    if not 0 < limit <= num(block.get("gas_limit", 0)):
        raise Unusable("invalid transaction or block gas limit")
    if price < 0 or price < num(block.get("basefee", 0)):
        raise Unusable("gas price is below the base fee")
    if not 0 <= value < 1 << 256:
        raise Unusable("invalid call value")
    intrinsic, floor = call_costs(work)
    if limit < intrinsic:
        raise Unusable("gas limit is below intrinsic gas")
    if limit < floor:
        raise Unusable("gas limit is below the calldata floor")

    pre = {}
    for a in work["accounts"]:
        slots = a.get("storage") or {}
        pairs = slots.items() if isinstance(slots, dict) else slots
        pre[f"0x{num(a['address']):040x}"] = {
            "nonce": hex(num(a.get("nonce", 0))),
            "balance": hex(num(a.get("balance", 0))),
            "code": "0x" + byte_string(a.get("code", "0x")).hex(),
            "storage": {word(k): word(v) for k, v in pairs},
        }
    caller = f"0x{num(tx['caller']):040x}"
    sender = pre.setdefault(caller, {"nonce": "0x0", "balance": "0x0", "code": "0x", "storage": {}})
    nonce = num(sender["nonce"])
    if nonce < 0 or nonce >= (1 << 64) - 1:
        raise Unusable("sender nonce is outside the transaction range")
    code = byte_string(sender["code"])
    if code and not delegated(fork, code):
        raise Unusable("sender code is prohibited on this fork")
    if num(sender["balance"]) < value:
        raise Unusable("the caller cannot pay the call value")
    # State-test execution increments the nonce before entering the frame. In
    # particular, changing 0 to 1 can change EXTCODEHASH or CREATE behavior.
    if nonce == 0:
        raise Unusable("cannot preserve a zero execution-time sender nonce")
    sender["nonce"] = hex(nonce - 1)
    # A reference EVM buys gas before the first step and the benchmark runner does not. Prepay it
    # so that BALANCE of the caller reads the same in both.
    prepaid = num(sender["balance"]) + limit * price
    if not 0 <= prepaid < 1 << 256:
        raise Unusable("prepaid sender balance exceeds the state-test range")
    sender["balance"] = hex(prepaid)

    zero = word(0)
    out = {
        "sender": caller,
        # revm insists on the field but uses `sender` when it is present. Nothing is signed.
        "secretKey": zero,
        "to": f"0x{num(tx['to']):040x}",
        "nonce": sender["nonce"],  # the runner ignores tx.nonce
        "gasPrice": hex(price),
        "gasLimit": [hex(limit)],
        "value": [hex(value)],
        "data": ["0x" + byte_string(tx["input"]).hex()],
    }
    if tx.get("access_list"):
        out["accessLists"] = [[
            {"address": e["address"],
             "storageKeys": [word(k) for k in e.get("storageKeys", e.get("storage_keys", []))]}
            for e in tx["access_list"]]]
    return {work["name"]: {
        "env": {
            "currentCoinbase": f"0x{num(block.get('coinbase', 0)):040x}",
            "currentNumber": hex(num(block.get("number", 0))),
            "currentTimestamp": hex(num(block.get("timestamp", 0))),
            "currentGasLimit": hex(num(block.get("gas_limit", 0))),
            "currentBaseFee": hex(num(block.get("basefee", 0))),
            "currentRandom": word(block.get("prevrandao", 0)),
            "currentDifficulty": "0x0",
            "currentExcessBlobGas": "0x0",  # blob base fee 1, as in src/bench.silk
        },
        "pre": pre,
        "transaction": out,
        # The roots are unknown, so both tools report a mismatch after they print the trace.
        "post": {FORKS[fork]: [{"hash": zero, "logs": zero,
                                "indexes": {"data": 0, "gas": 0, "value": 0}}]},
    }}


# ---- traces ----

class Trace:
    """Streams steps from a trace. `end` holds the outcome once the steps are used up."""

    def __init__(self, name, lines):
        self.name, self.lines = name, lines
        self.steps, self.end = 0, None
        self.dialect = None

    def __iter__(self):
        last, closed = None, False
        for n, line in enumerate(self.lines, 1):
            # Both reference tools mix progress text and indented reports into the stream.
            if not line.startswith('{"'):
                continue
            try:
                row = json.loads(line)
                if "pc" in row:
                    if closed:
                        raise Unusable(f"{self.name}: line {n}: more than one transaction")
                    dialect = "silk" if "tier" in row else "eip3155"
                    if self.dialect and self.dialect != dialect:
                        raise Unusable(f"{self.name}: line {n}: mixed trace formats")
                    self.dialect = dialect
                    step = {k: num(row[k]) for k in FIELDS[:-1]}
                    step["stack"] = [num(v) for v in row["stack"]]
                    step["refund"] = num(row.get("refund", 0))
                    step["name"] = row.get("opName", "")
                    self.steps += 1
                    last, self.end = step, None
                    yield step
                elif "summary" in row or "output" in row:
                    if "summary" in row:
                        self.dialect = "silk"
                    # go-ethereum also prints one of these for each failed inner call. The
                    # transaction's own always follows a step of the outermost frame.
                    if "summary" in row or not last or last["depth"] == 1:
                        self.end = self.outcome(row, last)
                    closed = "summary" in row or "stateRoot" in row
                elif "stateRoot" in row:
                    closed = True
            except (ValueError, KeyError, TypeError) as e:
                raise Unusable(f"{self.name}: line {n}: bad record ({e!r})") from None
        # A call straight to a precompile has an outcome and no steps.
        if not self.end or not closed:
            raise Unusable(f"{self.name}: no final summary: the trace is truncated, "
                           "or the EVM rejected the transaction")

    def outcome(self, row, last):
        if "summary" in row:
            if row["steps"] != self.steps:
                raise Unusable(f"{self.name}: summary counts {row['steps']} steps, "
                               f"the file has {self.steps}")
            return {"success": row["success"], "output": row["output_hex"],
                    "net": num(row["gas_used"])}
        out = {"output": "0x" + row["output"].removeprefix("0x")}
        if "evmResult" in row:  # revm: gas after refunds, with the intrinsic charge
            out.update(success=row["evmResult"].startswith("Success"), net=num(row["gasUsed"]))
        else:  # go-ethereum: gas of the execution alone
            out.update(success="error" not in row, spent=num(row["gasUsed"]),
                       refund=last["refund"] if last else 0)
        return out


def net_gas(end, start, work):
    """Transaction gas from an execution-only figure: intrinsic gas, refund cap, EIP-7623."""
    if "net" in end:
        return end["net"]
    if work is None:
        return None
    intrinsic, floor = call_costs(work)
    limit = num(work["tx"]["gas_limit"])
    if limit < max(intrinsic, floor):
        raise Unusable("workload cannot pay the call gas charges")
    used = (intrinsic if start is None else limit - start) + end["spent"]
    if end["success"]:
        used -= min(end["refund"], used // 5)
    return max(used, floor)


def implicit_stop(trace, peer, step, other, before, work):
    """--trace has no record when execution runs off the end of the code; EIP-3155 tools print
    a STOP there. True if `step` is that record and `other` has already left the frame."""
    if trace.dialect != "eip3155" or peer.dialect != "silk":
        return False
    if not step or step["op"] != 0 or (other and other["depth"] >= step["depth"]):
        return False
    target = None
    if work and step["depth"] == 1:
        target = num(work["tx"]["to"])
    elif work:
        parent = before.get(step["depth"] - 1)
        if parent and parent["op"] in (0xF1, 0xF2, 0xF4, 0xFA) and len(parent["stack"]) >= 2:
            target = parent["stack"][-2] & ((1 << 160) - 1)
    if target is not None:
        codes = {num(a["address"]): a.get("code", "0x") for a in work["accounts"]}
        code = byte_string(codes.get(target, "0x"))
        if delegated(work["hardfork"], code):
            code = byte_string(codes.get(int.from_bytes(code[3:], "big"), "0x"))
        if step["pc"] < len(code):
            return False  # The STOP lies inside the actual bytecode.
    prev = before.get(step["depth"])
    if not prev:  # revm also prints one for a creation with empty init code
        outer = before.get(step["depth"] - 1)
        return (step["pc"] == 0 and outer is not None and outer["op"] in (0xF0, 0xF5)
                and outer["stack"][-3:-2] == [0])
    if prev["op"] in HALTS:
        return False
    width = prev["op"] - 0x5F if 0x60 <= prev["op"] <= 0x7F else 0
    return step["pc"] == prev["pc"] + 1 + width


def show(step):
    if not step:
        return "(trace ended)"
    stack = " ".join(hex(v) for v in step["stack"][-4:])
    more = "... " if len(step["stack"]) > 4 else ""
    return (f"depth {step['depth']} pc {step['pc']} {step['name'] or hex(step['op'])} "
            f"gas {step['gas']} mem {step['memSize']} stack[{len(step['stack'])}] {more}{stack}")


def diff(left, right, work=None, context=3, out=None):
    """Prints the verdict. True if the traces agree."""
    li, ri = iter(left), iter(right)
    a, b = next(li, None), next(ri, None)
    start = [t and t["gas"] for t in (a, b)]
    before, recent, same, stops = {}, deque(maxlen=context), 0, 0
    while a or b:
        bad = [k for k in FIELDS if a[k] != b[k]] if a and b else ["length"]
        if bad:
            if implicit_stop(left, right, a, b, before, work):
                a, stops = next(li, None), stops + 1
                continue
            if implicit_stop(right, left, b, a, before, work):
                b, stops = next(ri, None), stops + 1
                continue
            print(f"DIVERGED after {same} equal steps: {', '.join(bad)}", file=out)
            for step in recent:
                print(f"    both   {show(step)}", file=out)
            print(f"  > left   {show(a)}\n  > right  {show(b)}", file=out)
            if a and b:
                if "stack" in bad and len(a["stack"]) == len(b["stack"]):
                    # Counted from the top, as DUPn and SWAPn do.
                    i = next(i for i, (x, y) in enumerate(zip(a["stack"][::-1], b["stack"][::-1]))
                             if x != y)
                    print(f"  stack item {i + 1} from the top: {hex(a['stack'][-1 - i])} "
                          f"vs {hex(b['stack'][-1 - i])}", file=out)
                prev = before.get(a["depth"])
                if "gas" in bad and prev and a["depth"] == b["depth"]:
                    print(f"  {prev['name']} at pc {prev['pc']} used {prev['gas'] - a['gas']} "
                          f"vs {prev['gas'] - b['gas']} gas", file=out)
            return False
        before[a["depth"]] = a
        for deeper in [d for d in before if d > a["depth"]]:
            del before[deeper]
        recent.append(a)
        same += 1
        a, b = next(li, None), next(ri, None)

    ends = [left.end, right.end]
    gas = [net_gas(e, s, work) for e, s in zip(ends, start)]
    if None in gas and all("spent" in e for e in ends):
        gas = [e["spent"] for e in ends]
    if None in gas and None in start:
        raise Unusable("a workload is required to compare zero-step execution gas")
    rows = [("success", *(e["success"] for e in ends)), ("output", *(e["output"] for e in ends))]
    if None not in gas:
        rows.append(("gas", *gas))
    bad = [r for r in rows if r[1] != r[2]]
    if bad:
        print(f"DIVERGED in the outcome after {same} equal steps", file=out)
        for name, x, y in bad:
            print(f"  {name}: {x} vs {y}", file=out)
        return False
    note = f", {stops} implicit STOP" if stops else ""
    note += "" if None not in gas else "; final gas not compared"
    print(f"AGREE on {same} steps{note}", file=out)
    return True


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except ValueError as e:
        raise Unusable(f"{path}: {e}") from None


def opened(path):
    return sys.stdin if path == "-" else open(path, encoding="utf-8", errors="replace")


def main(argv=None):
    p = argparse.ArgumentParser(description="Compare instruction traces with another EVM.")
    sub = p.add_subparsers(dest="command", required=True)
    e = sub.add_parser("export", help="rewrite a workload as a state test")
    e.add_argument("workload")
    e.add_argument("statetest")
    d = sub.add_parser("diff", help="find the first step where two traces differ")
    d.add_argument("left")
    d.add_argument("right")
    d.add_argument("--workload", help="needed to compare final gas with go-ethereum")
    d.add_argument("--context", type=int, default=3, help="equal steps to show (default 3)")
    args = p.parse_args(argv)
    try:
        if args.command == "export":
            test = state_test(load(args.workload))
            with open(args.statetest, "w", encoding="utf-8") as f:
                json.dump(test, f, indent=1)
                f.write("\n")
            return 0
        if args.left == args.right == "-" or args.context < 0:
            p.error("only one side can be standard input, and --context cannot be negative")
        work = load(args.workload) if args.workload else None
        with opened(args.left) as x, opened(args.right) as y:
            same = diff(Trace("left", x), Trace("right", y), work, args.context)
        return 0 if same else 1
    except (Unusable, OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
        print(f"step_diff: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
