"""Unit tests for step_diff.py: python3 scripts/test_step_diff.py. No build needed."""

import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest

import step_diff as S

CALLER, TARGET, INNER = ("0x" + c * 20 for c in ("11", "cc", "bb"))
WORK = {
    "name": "t", "hardfork": "OSAKA",
    "tx": {"caller": CALLER, "to": TARGET, "value": "0x0", "input": "0x", "gas_limit": "0x100000",
           "gas_price": "0x7", "nonce": 9, "access_list": []},
    "block": {"number": "0x1", "timestamp": "0x1", "coinbase": "0x0", "basefee": "0x7",
              "prevrandao": "0x0", "gas_limit": "0x7fffffffffffffff", "chain_id": "0x1"},
    "accounts": [{"address": CALLER, "balance": "0x64", "nonce": 3, "code": "0x", "storage": []},
                 {"address": TARGET, "balance": "0x0", "nonce": 1, "code": "0x6001600201",
                  "storage": [["0x0", "0x5"]]}],
}
G = 0x100000 - 21000
# pc, op, gas, depth, stack, memSize, refund
ADD = [(0, 0x60, G, 1, [], 0, 0), (2, 0x60, G - 3, 1, [1], 0, 0), (4, 0x01, G - 6, 1, [1, 2], 0, 0)]
STOP = (5, 0x00, G - 9, 1, [3], 0, 0)


def silk(steps, success=True, gas=21009, output="0x", count=None):
    """What src/observe.silk prints."""
    rows = [{"step": i, "pc": pc, "op": op, "opName": f"OP{op}", "gas": gas_, "gasCost": 0,
             "depth": d, "stack": [hex(v) for v in st], "memSize": m, "refund": r, "tier": 0}
            for i, (pc, op, gas_, d, st, m, r) in enumerate(steps)]
    rows.append({"summary": True, "engine": "guillotine-silk", "workload": "t", "success": success,
                 "gas_used": gas, "output_hex": output, "steps": len(steps) if count is None else count})
    return [json.dumps(r) + "\n" for r in rows]


def geth(steps, spent=9, output="", error=None):
    rows = [{"pc": pc, "op": op, "gas": hex(g), "gasCost": "0x3", "memSize": m,
             "stack": [hex(v) for v in st], "depth": d, "refund": r, "opName": f"OP{op}"}
            for pc, op, g, d, st, m, r in steps]
    rows.append({"output": output, "gasUsed": hex(spent), **({"error": error} if error else {})})
    rows.append({"stateRoot": "0x00"})
    return [json.dumps(r) + "\n" for r in rows] + ["[\n", "  {\n", '    "name": "t"\n', "  }\n", "]\n"]


def revm(steps, gas=21009, output="0x", result="Success: Stop"):
    rows = [{"pc": pc, "depth": d, "opName": f"OP{op}", "op": op, "gas": hex(g), "gasCost": "0x3",
             "stack": [hex(v) for v in st], "returnData": "0x", "refund": hex(r), "memSize": hex(m)}
            for pc, op, g, d, st, m, r in steps]
    rows.append({"stateRoot": "0x00", "output": output, "gasUsed": gas, "evmResult": result})
    return ["\n", "Running tests in t.json...\n"] + [json.dumps(r) + "\n" for r in rows]


def check(left, right, work=WORK):
    out = io.StringIO()
    same = S.diff(S.Trace("left", left), S.Trace("right", right), work, out=out)
    return same, out.getvalue()


def edit(steps, i, **kw):
    names = ("pc", "op", "gas", "depth", "stack", "memSize", "refund")
    row = dict(zip(names, steps[i])) | kw
    return steps[:i] + [tuple(row[n] for n in names)] + steps[i + 1:]


class Diff(unittest.TestCase):
    def test_formats_agree(self):
        full = ADD + [STOP]
        traces = [silk(full), geth(full), revm(full)]
        for a in traces:
            for b in traces:
                self.assertEqual(check(a, b), (True, "AGREE on 4 steps\n"))

    def test_each_field_is_compared(self):
        full = ADD + [STOP]
        for field, value in [("pc", 9), ("op", 0x02), ("gas", G - 7), ("depth", 2),
                             ("memSize", 32), ("stack", [1, 3]), ("stack", [2])]:
            same, text = check(silk(edit(full, 2, **{field: value})), geth(full))
            self.assertFalse(same, field)
            self.assertIn("DIVERGED after 2 equal steps", text)
            self.assertIn(field, text.splitlines()[0])

    def test_refund_position_is_not_a_divergence(self):
        full = ADD + [STOP]
        self.assertTrue(check(silk(edit(full, 1, refund=4800)), geth(full))[0])

    def test_gas_is_charged_to_the_previous_step(self):
        wrong = edit(ADD + [STOP], 3, gas=G - 10)
        text = check(silk(wrong), geth(ADD + [STOP]))[1]
        self.assertIn("OP1 at pc 4 used 4 vs 3 gas", text)

    def test_stack_item_is_counted_from_the_top(self):
        text = check(silk(edit(ADD, 2, stack=[7, 2])), revm(ADD))[1]
        self.assertIn("stack item 2 from the top: 0x7 vs 0x1", text)

    def test_running_off_the_code(self):
        for a, b in [(silk(ADD), geth(ADD + [STOP])), (revm(ADD + [STOP]), silk(ADD))]:
            self.assertEqual(check(a, b), (True, "AGREE on 3 steps, 1 implicit STOP\n"))

    def test_only_an_implicit_stop_may_be_missing(self):
        for a, b in [(silk(ADD), silk(ADD + [STOP])), (silk(ADD + [STOP]), silk(ADD)),
                     (geth(ADD), geth(ADD + [STOP]))]:
            self.assertFalse(check(a, b)[0])
        explicit = copy.deepcopy(WORK)
        explicit["accounts"][1]["code"] += "00"
        self.assertFalse(check(silk(ADD), geth(ADD + [STOP]), explicit)[0])
        explicit["accounts"].append({"address": INNER, "code": "0x600160020100"})
        explicit["accounts"][1]["code"] = "0xef0100" + INNER[2:]
        self.assertFalse(check(silk(ADD), geth(ADD + [STOP]), explicit)[0])
        for extra in [(9, 0, G - 9, 1, [3], 0, 0), (5, 0x5B, G - 9, 1, [3], 0, 0)]:
            self.assertFalse(check(silk(ADD), geth(ADD + [extra]))[0])
        revert = [(0, 0xFD, G, 1, [0, 0], 0, 0)]
        self.assertFalse(check(silk(revert), geth(revert + [(1, 0, G, 1, [], 0, 0)]))[0])
        self.assertFalse(check(silk(ADD[:2]), geth(ADD))[0])

    def test_inner_frames(self):
        call = (0, 0xF1, G, 1, [0, 0, 0, 0, 0, 0xBB, 99], 0, 0)
        push = (0, 0x61, 99, 2, [], 0, 0)  # PUSH2 at the end of the code, operand cut short
        end = (1, 0x00, G - 50, 1, [1], 0, 0)
        both = [call, push, (3, 0x00, 96, 2, [0], 0, 0), end]
        self.assertTrue(check(silk([call, push, end], gas=21050), geth(both, 50))[0])
        # Both frames run off their code, so --trace ends inside the inner one.
        work = copy.deepcopy(WORK)
        work["accounts"][1]["code"] = "0xf1"
        self.assertTrue(check(silk([call, push], gas=21050), geth(both, 50), work)[0])
        work["accounts"].append({"address": "0xbb", "code": "0x61000000"})
        self.assertFalse(check(silk([call, push, end], gas=21050), geth(both, 50), work)[0])

    def test_empty_init_code(self):
        for size, same in [(0, True), (1, False)]:
            create = (0, 0xF0, G, 1, [size, 0, 0], 0, 0)
            end = (1, 0x00, G - 32000, 1, [5], 0, 0)
            inner = (0, 0x00, 900, 2, [], 0, 0)
            got = check(silk([create, end], gas=53000), revm([create, inner, end], 53000))
            self.assertEqual(got[0], same)

    def test_failed_inner_call_is_not_the_outcome(self):
        rows = [(0, 0xF1, G, 1, [0] * 7, 0, 0), (0, 0xFE, 99, 2, [], 0, 0),
                (1, 0x00, G - 200, 1, [0], 0, 0)]
        inner = json.dumps({"output": "", "gasUsed": "0x63", "error": "invalid opcode"}) + "\n"
        ref = geth(rows, 200)
        ref.insert(2, inner)
        self.assertTrue(check(silk(rows, gas=21200), ref)[0])
        # Cut right after that record, the reference has no outcome of its own.
        with self.assertRaisesRegex(S.Unusable, "right: no final summary"):
            check(silk(rows[:2]), ref[:3])

    def test_outcome(self):
        full = ADD + [STOP]
        for bad, field in [(silk(full, success=False), "success: False vs True"),
                           (silk(full, output="0x01"), "output: 0x01 vs 0x"),
                           (silk(full, gas=21010), "gas: 21010 vs 21009")]:
            for ref in (geth(full), revm(full)):
                same, text = check(bad, ref)
                self.assertFalse(same)
                self.assertIn(field, text)
        same, text = check(silk(full, gas=1), geth(full), work=None)
        self.assertTrue(same)
        self.assertIn("final gas not compared", text)

    def test_net_gas(self):
        def net(fork, data, spent, refund, success=True):
            work = copy.deepcopy(WORK)
            work["hardfork"] = fork
            work["tx"]["input"] = data
            cost = 21000 + sum(16 if b else 4 for b in bytes.fromhex(data[2:]))
            end = {"success": success, "spent": spent, "refund": refund}
            return S.net_gas(end, 0x100000 - cost, work)
        self.assertEqual(net("CANCUN", "0x", 5000, 4800), 21200)
        self.assertEqual(net("CANCUN", "0x", 5000, 9000), 20800)  # one fifth of 26,000
        self.assertEqual(net("CANCUN", "0x", 5000, 4800, False), 26000)
        self.assertEqual(net("CANCUN", "0x0100", 9, 0), 21029)
        self.assertEqual(net("PRAGUE", "0x0100", 9, 0), 21050)  # EIP-7623 floor

    def test_unusable_traces(self):
        good = silk(ADD)
        for bad, why in [([line for line in geth(ADD) if "stateRoot" not in line], "no final summary"), (good[:-1], "no final summary"), (silk(ADD, count=9), "counts 9 steps"),
                         (["Running tests\n"], "rejected the transaction"),
                         ([good[0][:40] + "\n"] + good[1:], "line 1: bad record"),
                         ([good[0].replace('"pc": 0', '"pc": null')] + good[1:], "bad record"),
                         (good + good, "more than one transaction")]:
            with self.assertRaisesRegex(S.Unusable, why):
                list(S.Trace("t", bad))

    def test_precompile_call_has_no_steps(self):
        self.assertTrue(check(silk([], gas=24000), revm([], 24000))[0])
        self.assertFalse(check(silk([], gas=24000), revm([], 24001))[0])
        work = copy.deepcopy(WORK)
        work["tx"]["to"] = "0x04"
        self.assertTrue(check(silk([], gas=21015), geth([], spent=15), work)[0])
        self.assertFalse(check(silk([], gas=21015), geth([], spent=14), work)[0])
        with self.assertRaisesRegex(S.Unusable, "workload"):
            check(silk([], gas=21015), geth([], spent=15), None)
        work["tx"]["input"] = "0x0100"
        self.assertTrue(check(silk([], gas=21050), geth([], spent=18), work)[0])
        work["tx"]["access_list"] = [{"address": INNER, "storage_keys": ["0x0"]}]
        self.assertTrue(check(silk([], gas=25338), geth([], spent=18), work)[0])
        work["tx"]["access_list"] = {}
        with self.assertRaisesRegex(S.Unusable, "access list"):
            check(silk([], gas=21050), geth([], spent=18), work)


class Export(unittest.TestCase):
    def test_state_test(self):
        t = S.state_test(WORK)["t"]
        self.assertEqual(list(t["post"]), ["Osaka"])
        self.assertEqual(t["transaction"]["sender"], CALLER)
        self.assertEqual(t["transaction"]["nonce"], "0x2")
        self.assertEqual(t["pre"][CALLER]["nonce"], "0x2")
        self.assertEqual(int(t["pre"][CALLER]["balance"], 16), 100 + 7 * 0x100000)
        self.assertEqual(t["pre"][TARGET]["storage"], {S.word(0): S.word(5)})
        self.assertNotIn("accessLists", t["transaction"])

    def test_access_list_and_object_storage(self):
        work = copy.deepcopy(WORK)
        work["tx"]["access_list"] = [{"address": INNER, "storage_keys": ["0x1"]}]
        work["accounts"][1]["storage"] = {"0x2": "0x3"}
        t = S.state_test(work)["t"]
        self.assertEqual(t["transaction"]["accessLists"],
                         [[{"address": INNER, "storageKeys": [S.word(1)]}]])
        self.assertEqual(t["pre"][TARGET]["storage"], {S.word(2): S.word(3)})

    def test_refuses_what_a_reference_would_reject(self):
        for path, value, why in [(("tx", "gas_limit"), "0x1000001", "transaction cap"),
                                 (("tx", "gas_limit"), 20999, "intrinsic"),
                                 (("accounts", 0, "nonce"), (1 << 64) - 1, "nonce"),
                                 (("accounts", 0, "code"), "0x00", "sender code"),
                                 (("tx", "to"), "0x", "contract creation"),
                                 (("tx", "to"), None, "contract creation"),
                                 (("block", "gas_limit"), "0x10", "block gas limit"),
                                 (("tx", "gas_price"), "0x6", "base fee"),
                                 (("tx", "value"), "0x65", "call value"),
                                 (("block", "chain_id"), "0x2", "chain id"),
                                 (("hardfork",), "BERLIN", "hardfork")]:
            work = copy.deepcopy(WORK)
            at = work
            for key in path[:-1]:
                at = at[key]
            at[path[-1]] = value
            with self.assertRaisesRegex(S.Unusable, why):
                S.state_test(work)

    def test_gas_thresholds(self):
        work = copy.deepcopy(WORK)
        work["tx"]["input"] = "0x01"
        for fork, minimum in [("CANCUN", 21016), ("PRAGUE", 21040), ("OSAKA", 21040)]:
            work["hardfork"] = fork
            work["tx"]["gas_limit"] = minimum - 1
            with self.assertRaisesRegex(S.Unusable, "intrinsic|floor"):
                S.state_test(work)
            work["tx"]["gas_limit"] = minimum
            S.state_test(work)
        work["tx"]["access_list"] = [{"address": INNER, "storageKeys": ["0x0"]}]
        work["tx"]["gas_limit"] = 25315
        with self.assertRaisesRegex(S.Unusable, "intrinsic"):
            S.state_test(work)
        work["tx"]["gas_limit"] += 1
        S.state_test(work)

    def test_delegated_sender(self):
        work = copy.deepcopy(WORK)
        work["accounts"][0]["code"] = "0xef0100" + INNER[2:]
        for fork in ("PRAGUE", "OSAKA"):
            work["hardfork"] = fork
            self.assertEqual(S.state_test(work)["t"]["pre"][CALLER]["code"], "0xef0100" + INNER[2:])
        work["hardfork"] = "CANCUN"
        with self.assertRaisesRegex(S.Unusable, "sender code"):
            S.state_test(work)

    def test_chain_id_is_explicit(self):
        work = copy.deepcopy(WORK)
        work["accounts"][1]["code"] = "0x465f5260205ff3"  # return CHAINID
        for chain in (None, 0, 2):
            if chain is None:
                del work["block"]["chain_id"]
            else:
                work["block"]["chain_id"] = chain
            with self.assertRaisesRegex(S.Unusable, "chain id"):
                S.state_test(work)
        work["block"]["chain_id"] = 1
        self.assertEqual(S.state_test(work)["t"]["pre"][TARGET]["code"], "0x465f5260205ff3")

    def test_execution_nonce(self):
        work = copy.deepcopy(WORK)
        work["accounts"][1]["code"] = "0x333f5f5260205ff3"  # return EXTCODEHASH(CALLER)
        work["block"]["basefee"] = work["tx"]["gas_price"] = 0
        for balance in (0, 50):
            work["accounts"][0].update(balance=balance, nonce=0)
            with self.assertRaisesRegex(S.Unusable, "zero execution-time"):
                S.state_test(work)
            for nonce in (1, 3):
                work["accounts"][0]["nonce"] = nonce
                test = S.state_test(work)["t"]
                self.assertEqual(test["transaction"]["nonce"], hex(nonce - 1))
                self.assertEqual(S.num(test["pre"][CALLER]["nonce"]) + 1, nonce)
                self.assertEqual(S.num(test["pre"][CALLER]["balance"]), balance)


class Command(unittest.TestCase):
    def test_exit_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            def put(name, lines):
                path = Path(tmp) / name
                path.write_text("".join(lines))
                return str(path)
            work, a = put("w.json", json.dumps(WORK)), put("a", silk(ADD))
            b, c = put("b", geth(ADD + [STOP])), put("c", geth(edit(ADD, 1, gas=1)))
            cut, st = put("cut", silk(ADD)[:-1]), str(Path(tmp) / "st.json")
            quiet = io.StringIO()
            with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
                self.assertEqual(S.main(["diff", a, b, "--workload", work]), 0)
                self.assertEqual(S.main(["diff", a, c]), 1)
                self.assertEqual(S.main(["diff", a, cut]), 2)
                self.assertEqual(S.main(["diff", a, str(Path(tmp) / "none")]), 2)
                self.assertEqual(S.main(["export", work, st]), 0)
                self.assertEqual(S.main(["export", a, st]), 2)
            self.assertEqual(json.loads(Path(st).read_text()), S.state_test(WORK))


if __name__ == "__main__":
    unittest.main()
