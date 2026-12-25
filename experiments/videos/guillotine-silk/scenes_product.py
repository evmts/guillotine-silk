"""Video 2: run one contract and check the answer."""

import json

from lib import AMBER, CARD, FAINT, INK, RED, SOFT, TEAL, Scene, Video, ease
from model import HERE

CHECK = json.loads((HERE / "data" / "crosscheck.json").read_text())
STEPS = CHECK["storage"]["steps"]
OPS = [("60 2a", "PUSH1 42"), ("60 01", "PUSH1 1"), ("55", "SSTORE"), ("60 01", "PUSH1 1"), ("54", "SLOAD"),
       ("60 00", "PUSH1 0"), ("52", "MSTORE"), ("60 20", "PUSH1 32"), ("60 00", "PUSH1 0"), ("f3", "RETURN")]


def title(c, t, at):
    c.text(64, 236, "Run one contract.", 76, "display", INK, ease(t, 0))
    c.text(64, 326, "Check the answer.", 76, "display", RED, ease(t, 0.4))
    c.text(68, 396, "A guillotine-silk tutorial: input, commands, output, proof", 28, "medium", SOFT, ease(t, 0.8))
    c.source("Commit 832d05c. Outputs in this video are expected values; the last scene says how they were checked.")


def bytecode(c, t, at):
    c.heading("1. The contract", t, "Store 42 in slot 1, read it back, return it")
    beat = 0.55
    now = min(9, max(0, int((t - 0.8) / beat)))
    done = t > 0.8 + 10 * beat
    for i, (hexes, op) in enumerate(OPS):
        col, row = i % 5, i // 5
        x, y = 64 + 234 * col, 160 + 104 * row
        hot = i == now and not done
        c.rect(x, y, x + 216, y + 88, "#FFF1D6" if hot else CARD, 10, outline=AMBER if hot else FAINT, w=3 if hot else 2)
        c.text(x + 18, y + 38, hexes, 24, "monob", INK)
        c.text(x + 18, y + 70, op, 20, "medium", SOFT)
    after = STEPS[now + 1]["stack"] if now < 9 else []
    stored, inmem = now >= 2, now >= 6
    cells = [("Stack", ", ".join(map(str, after)) or "empty"), ("Storage slot 1", "42" if stored else "0"),
             ("Memory word 0", "42" if inmem else "0"), ("Returned", "42" if done or now == 9 else "")]
    for i, (name, value) in enumerate(cells):
        x = 64 + 292 * i
        c.rect(x, 404, x + 276, 540, CARD, 12, outline=RED if i == 3 and value else FAINT)
        c.text(x + 22, 442, name, 21, "medium", SOFT)
        c.text(x + 22, 506, value, 42, "bold", INK)
    c.source("Bytecode from the unit test storageRoundTripAndGas in src/tests.silk")


def workload(c, t, at):
    c.heading("2. The workload file", t, "examples/storage.json in this bundle, shortened")
    c.code(64, 152, [
        '{ "name": "storage",',
        '  "hardfork": "OSAKA",',
        '  "block": { "number": 1, "gas_limit": 30000000, … },',
        '  "tx": { "caller": "0x…2000", "to": "0x…1000",',
        '          "gas_limit": 1000000, "input": "0x", … },',
        '  "accounts": [ { "address": "0x…1000",',
        '      "code": "0x602a60015560015460005260206000f3",',
        '      "nonce": 1, "balance": 0, "storage": {} } ] }'], 20, 44, w=740,
        hot=() if t < 1.2 else (1,) if t < 2.6 else (3, 4) if t < 4 else (5, 6, 7))
    for i, (a, b, y, s) in enumerate([("Fork", "OSAKA, PRAGUE or CANCUN", 190, 1.2), ("Transaction", "who calls whom, and the gas", 296, 2.6),
                                   ("Account", "the address that holds the code", 420, 4.0)]):
        k = ease(t, s)
        c.rect(836, y, 842, y + 76, AMBER, 3, k)
        c.text(862, y + 30, a, 26, "bold", INK, k)
        c.text(862, y + 63, b, 21, "regular", SOFT, k, maxw=360)
    c.source("Fields read by setup() in src/bench.silk. “…” marks text left out.")


def commands(c, t, at):
    c.heading("3. The commands", t, "Run from the repository root. Both need an authenticated cfbox.")
    c.code(64, 160, ["$ ./scripts/check.sh"], 22, 36, ease(t, 0.3), 1152, "Type check, 24 unit tests, release build")
    c.code(64, 290, [
        "$ ./scripts/cf_run.sh './scripts/build.sh &&",
        "    build/guillotine-silk-bench --engine guillotine-silk \\",
        "      --mode cold --min-samples 5 --max-samples 5 \\",
        "      --workload experiments/videos/guillotine-silk/examples/storage.json'"], 22, 40,
        ease(t, at[1]), 1152, "Build, then run the workload")
    a = ease(t, at[1] + 1)
    c.text(64, 552, "--mode cold", 21, "monob", INK, a)
    c.text(224, 552, "gives every sample a fresh world, so nothing is cached between runs.", 21, "regular", SOFT, a)
    c.source("Source: README.md, scripts/check.sh, scripts/cf_run.sh, src/bench.silk")


def output(c, t, at):
    c.heading("4. The output", t, "One JSON line, wrapped here. Expected values, not a captured run.")
    hot = () if t < at[1] else (2, 3, 4)
    c.code(64, 160, [
        '{"status":"ok","engine":"guillotine-silk",',
        ' "workload":"storage","mode":"cold",',
        ' "success":true,',
        ' "gas_used":43224,',
        ' "output_hex":"0x0000…002a",',
        ' "samples":5,"median_ns":…,"mean_ns":…,',
        ' "min_ns":…,"p95_ns":…}'], 23, 50, 1, 690, hot=hot)
    for i, (h, d, y) in enumerate([("success", "It did not revert or run out of gas.", 212),
                                   ("gas_used", "It should match to the unit.", 322),
                                   ("output_hex", "0x2a is 42, the stored value.", 432)]):
        a = ease(t, at[1] + 0.3 * i)
        c.rect(800, y - 8, 806, y + 60, AMBER, 3, a)
        c.text(828, y + 18, h, 25, "monob", INK, a)
        c.text(828, y + 52, d, 21, "regular", SOFT, a, maxw=388)
    c.source("Output format: benchMain in src/bench.silk. output_hex is shortened.")


def gas(c, t, at):
    c.heading("5. Why 43,224 gas", t)
    parts = [("Transaction base", 21000, TEAL), ("SSTORE, cold and new", 22100, RED), ("Everything else", 124, AMBER)]
    x, scale = 64, 1152 / 43224
    for i, (name, v, color) in enumerate(parts):
        g = ease(t, 0.3 + 0.5 * i, 0.7)
        w = max(v * scale, 6)
        c.rect(x, 160, x + (w - 3) * g, 230, color, 4)
        if i < 2:
            c.text(x + 4, 266, name, 23, "medium", INK, g)
            c.text(x + 4, 302, f"{v:,}", 30, "bold", INK, g)
        else:
            c.text(1216, 266, "Other", 23, "medium", INK, g, anchor="rs")
            c.text(1216, 302, "124", 30, "bold", INK, g, anchor="rs")
        x += w
    c.text(64, 372, "Inside the 124", 24, "bold", INK, ease(t, 2.0))
    for i, (n, v) in enumerate([("six pushes", 18), ("warm SLOAD", 100), ("MSTORE", 3), ("one memory word", 3)]):
        a, x = ease(t, 2.1 + 0.2 * i), 64 + 292 * i
        c.rect(x, 394, x + 276, 536, CARD, 12, a, outline=FAINT)
        c.text(x + 22, 464, str(v), 46, "bold", INK, a, CARD)
        c.text(x + 22, 508, n, 23, "medium", SOFT, a, CARD)
    c.source("Costs from src/tests.silk (22,224 for the call) and prepare() in src/tx.silk (21,000)")


def failure(c, t, at):
    c.heading("6. What failure looks like", t, "Same file with gas_limit lowered to 43,000")
    left = ['"status":"ok"', '"success":true', '"gas_used":43224', '"output_hex":"0x00…2a"']
    right = ['"status":"ok"', '"success":false', '"gas_used":43000', '"output_hex":"0x"']
    c.text(64, 184, "gas_limit 1,000,000", 25, "bold", INK)
    c.code(64, 204, left, 25, 56, 1, 550)
    a = ease(t, 0.5)
    c.text(666, 184, "gas_limit 43,000", 25, "bold", INK, a)
    c.code(666, 204, right, 25, 56, a, 550, hot=(1,) if t > at[1] else ())
    b = ease(t, at[1])
    c.text(64, 516, "status", 28, "monob", INK, b)
    c.text(186, 516, "says the runner worked.", 28, "medium", SOFT, b)
    c.text(666, 516, "success", 28, "monob", RED, b)
    c.text(806, 516, "says the contract did.", 28, "medium", SOFT, b)
    c.source("Runner behaviour read from src/bench.silk; gas and success cross-checked on EthereumJS")


def honest(c, t, at):
    c.heading("What we checked, and what we did not", t)
    rows = [("Not run", AMBER, "guillotine-silk itself", "Its rules allow builds only in its own containers.", 0.2),
            ("Matched", TEAL, "EthereumJS 10.2.0, a separate EVM", "Both gas limits gave the success, gas and output shown.", at[1]),
            ("Matched", TEAL, "The project's own unit test", "It expects the same 22,224 gas for this bytecode.", at[2])]
    for i, (tag, color, h, d, s) in enumerate(rows):
        a, y = ease(t, s), 146 + 144 * i
        c.rect(64, y, 1216, y + 122, CARD, 12, a, outline=FAINT)
        c.rect(88, y + 38, 226, y + 84, color, 8, a, CARD)
        c.text(157, y + 69, tag, 23, "bold", "#FFFFFF", a, color, "ms")
        c.text(256, y + 55, h, 29, "bold", INK, a, CARD)
        c.text(256, y + 92, d, 23, "regular", SOFT, a, CARD)
    c.source("Rerun: node crosscheck.mjs in this bundle")


VIDEO = Video("product", "guillotine-silk: run one contract and check the answer", [
    Scene(title, "Let's take one small contract from input to a checked answer."),
    Scene(bytecode,
          "The contract is 16 bytes. It stores 42 in slot 1 and reads it back.",
          "Then it copies 42 to memory and returns it."),
    Scene(workload, "Wrap it in a workload file: a hardfork, a transaction, and the account that holds the code."),
    Scene(commands,
          "With cfbox signed in, check.sh runs the type check, unit tests and build.",
          "Then build again and point the benchmark runner at your file."),
    Scene(output,
          "It prints one line of JSON. Timings vary from run to run.",
          "Check these three instead: success, gas_used and output_hex."),
    Scene(gas, "The gas adds up: 21,000 to start, 22,100 to fill a new slot, and 124 for the rest."),
    Scene(failure,
          "Now lower the gas limit to 43,000 and the call runs out of gas.",
          "status still says ok, so read success to know if the contract worked."),
    Scene(honest,
          "We could not run the Silk build here, so these are expected values.",
          "A separate EVM ran both cases and returned the same results.",
          "The project's own unit test also expects this gas."),
])
