"""Run inside cf_run.sh after scripts/build.sh. Needs no EEST or benchmark bundle.

Drives both released runners through success, failure and recovery with small local inputs.
"""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile

COUNTER, REVERTER = "0x" + "10" * 20, "0x" + "20" * 20
CALLS = 4
# Slot 0 += 1, clear slot 2, call REVERTER in a loop, count the failed calls in slot 1, and
# return the three slots.
HEAD = f"600054600101600055600060025560{CALLS:02x}"
CODE = (f"0x{HEAD}5b6000600060006000600073{REVERTER[2:]}620186a0f11560015401600155"
        f"600190038060{len(HEAD) // 2:02x}57600054600052600154602052600254604052" "60606000f3")
# Set slot 0, clear slot 1 for a refund, log, and revert all of it.
REVERTER_CODE = "0x6063600055600060015560006000a060006000fd"
# A revert also undoes warm slots, so each REVERTER call pays the cold prices again.
REVERTER_GAS = 22106 + 5006 + 381 + 6
GAS = (21000 + 3 + 2100 + 9 + 2900 + 5006 + 3 + CALLS * (1 + 21 + REVERTER_GAS + 12 + 15 + 10)
       + 2600 + 2100 + 20000 + (CALLS - 1) * 300 + 3 * 112 + 6 - 4800)
OUTPUT = "0x" + "".join(f"{v:064x}" for v in (8, CALLS, 0))

# The signed example transaction of EIP-155 and its sender.
SENDER = "0x9d8a62f656a8d1615c1294fd71e9cfb3e4855a4f"
SIGNED = ("0xf86c098504a817c800825208943535353535353535353535353535353535353535880de0b6b3a7640000"
          "8025a028ef61340bd939bc2195fe537567866003e1a15d3c71ff63e1590620aa636276"
          "a067cbe9d8997f761aecb703304b3800ccf555c9f3dc64214b297fb1966a3b6d83")
EMPTY_ROOT = "0x56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421"
EMPTY_LOGS = "0x1dcc4de8dec75d7aab85b567b6ccd41ad312451b948a7413f0a142fd40d49347"
BAD_SIGNATURE = "TransactionException.INVALID_SIGNATURE_VRS"
TOO_HIGH = "TransactionException.NONCE_MISMATCH_TOO_HIGH"


def run(tool, *args, **env):
    p = subprocess.run([f"build/guillotine-silk-{tool}", *map(str, args)], text=True,
                       capture_output=True, timeout=60, env=os.environ | env)
    return p.returncode, p.stdout, p.stderr


def check_bench(root):
    path, out = root / "workload.json", root / "trace"
    # The host reports both file and JSON errors. Each must appear exactly once.
    for contents in (None, "{"):
        if contents is not None:
            path.write_text(contents)
        code, text, err = run("bench", "--workload", path, "--trace", "-")
        assert (code, text) == (2, ""), (code, text, err)
        assert err.startswith(f"{path}: ") and err.count("\n") == 1 and err[len(str(path)) + 2:].strip(), err
    # Run out of gas, then retry with enough.
    for fork, gas, want in (("OSAKA", 60_000, (False, 60_000, "0x")),
                            ("OSAKA", 400_000, (True, GAS, OUTPUT)),
                            ("CANCUN", 400_000, (True, GAS, OUTPUT))):
        path.write_text(json.dumps({
            "name": "counter", "hardfork": fork, "block": {"chain_id": 1, "number": 1},
            "tx": {"caller": SENDER, "to": COUNTER, "input": "0x", "gas_limit": gas},
            "accounts": [{"address": COUNTER, "code": CODE, "storage": [["0x0", 7], ["0x2", 5]]},
                         {"address": REVERTER, "code": REVERTER_CODE, "storage": [["0x1", 9]]}]}))

        def same(row):
            got = tuple(row[k] for k in ("success", "gas_used", "output_hex"))
            assert got == want, (fork, gas, got, want)

        for mode in ("cold", "warm"):
            for tier in ("", "0", "1"):
                code, text, err = run("bench", "--workload", path, "--mode", mode, "--warmup", 1,
                                      "--min-samples", 3, "--max-samples", 3, "--target-ms", 0,
                                      GUILLOTINE_SILK_TIER=tier)
                assert (code, err) == (0, ""), (mode, tier, code, err)
                same(json.loads(text))
        assert run("bench", "--workload", path, "--trace", root / "missing" / "trace")[0] == 1
        assert run("bench", "--workload", path, "--trace", out) == (0, "", "")
        *steps, last = map(json.loads, out.read_text().splitlines())
        same(last)
        assert sum(s["opName"] == "REVERT" and s["depth"] == 2 for s in steps) == CALLS * want[0]

    workload = json.loads(path.read_text())
    for field, reason in (("name", "requires a nonempty name"), ("tx", "is missing tx"),
                          ("accounts", "is missing accounts"), ("hardfork", "requires a nonempty hardfork")):
        bad = workload.copy()
        del bad[field]
        path.write_text(json.dumps(bad))
        assert run("bench", "--workload", path, "--trace", "-") == (2, "", f"Workload {path} {reason}\n")
    path.write_text(json.dumps(workload | {"hardfork": "LONDON"}))
    assert run("bench", "--workload", path, "--trace", "-") == (
        2, "", f'Workload {path} uses unsupported hardfork "LONDON". Choose CANCUN, PRAGUE or OSAKA\n')


def case(error, raw):
    return {"hash": EMPTY_ROOT, "logs": EMPTY_LOGS, "txbytes": raw, "expectException": error,
            "indexes": {"data": 0, "gas": 0, "value": 0}}


def check_eest(root):
    """Rejected transactions must leave an empty state, so both expected hashes are constants."""
    good = {"env": {"currentGasLimit": "0x5208"}, "pre": {}, "transaction": {
        "sender": SENDER, "to": "0x" + "35" * 20, "nonce": "0x9", "gasPrice": "0x4a817c800",
        "data": ["0x"], "gasLimit": ["0x5208"], "value": ["0xde0b6b3a7640000"]},
        # Homestead predates EIP-155. In Osaka the signature is valid and the nonce is not.
        "post": {"Homestead": [case(BAD_SIGNATURE, SIGNED)],
                 "Osaka": [case(BAD_SIGNATURE, "0x"), case(TOO_HIGH, SIGNED)]}}
    path = root / "alpha.json"
    (root / "nested").mkdir()
    (root / "nested" / "beta.json").write_text(json.dumps({"beta": good}))
    (root / "notes.txt").write_text("not a fixture")

    def check(passed, *args, code=0, errors=()):
        failed = sum(e.startswith("FAIL ") for e in errors)
        want = (code, f"EEST SUMMARY: passed={passed} failed={failed} total={passed + failed}\n",
                list(errors))
        for tier in ("adaptive", "0", "1"):
            for threads in (1, 4):
                got, text, err = run("eest", "--dir", root, "--tier", tier, "--threads", threads,
                                     *args)
                assert (got, text, err.splitlines()) == want, (got, text, err, want)

    def break_case(fields):
        bad = copy.deepcopy(good)
        bad["post"]["Osaka"][1].update(fields)
        path.write_text(json.dumps({"alpha": bad}))

    def fault(fields, state=1, logs=1, got=TOO_HIGH, want=TOO_HIGH):
        break_case(fields)
        check(5, code=1, errors=[
            f"FAIL Osaka alpha #1 state={state} logs={logs} got={got} expected={want}"])

    def healthy():
        path.write_text(json.dumps({"alpha": good}))
        check(6)

    healthy()
    check(3, "--filter", "beta")
    check(0, "--filter", "no such test", code=1)
    fault({"hash": EMPTY_LOGS}, state=0)
    fault({"logs": EMPTY_ROOT}, logs=0)
    fault({"expectException": None}, want="valid")
    fault({"expectException": BAD_SIGNATURE}, want=BAD_SIGNATURE)
    fault({"txbytes": SIGNED[:-1] + "4"}, got=BAD_SIGNATURE)
    # Input the runner cannot use fails the run even when every executed case passes.
    path.write_text(json.dumps({"alpha": good | {"post": {"Atlantis": []}}}))
    check(3, code=1, errors=["unknown fork in fixture"])
    path.write_text(json.dumps({"alpha": good})[:-1])
    code, text, err = run("eest", "--dir", root)
    assert code == 1 and "passed=3 failed=0" in text and err.startswith(f"{path}: "), (text, err)
    # A worker that dies fails the run, whichever process reads the fixture.
    break_case({"hash": "0xzz"})
    for threads in (1, 4):
        code, text, err = run("eest", "--dir", root, "--threads", threads)
        assert code != 0 and "bad hex digit" in err, (code, text, err)
    healthy()


if __name__ == "__main__":
    for check in (check_bench, check_eest):
        with tempfile.TemporaryDirectory() as tmp:
            check(Path(tmp))
        print(check.__name__, "passed", flush=True)
