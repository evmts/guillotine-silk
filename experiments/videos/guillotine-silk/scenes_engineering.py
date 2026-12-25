"""Video 3: follow one loop from Tier 0 to Tier 1."""

import model
from facts import EXCERPTS, PROFILES
from lib import AMBER, CARD, FAINT, INK, RED, SOFT, TEAL, Scene, Video, ease

CODE = model.code_of("loop")
RUNS = {m: model.run(CODE, m) for m in ("tier0", "adaptive", "tier1")}
ITEMS = model.region(CODE, 2)[0]


def excerpt(c, key, x, y, a=1.0, size=19, lead=30, w=None, hot=()):
    path, line, lines = EXCERPTS[key]
    end = f"-{line + len(lines) - 1}" if len(lines) > 1 else ""
    return c.code(x, y, lines, size, lead, a, w, f"{path}:{line}{end}", hot)


def strip(c, y, hot=(), color=AMBER, first=0, last=21, x=64, w=52, a=1.0):
    """The bytecode as a row of byte cells with offsets."""
    for i in range(first, last):
        x0 = x + (i - first) * (w + 3)
        on = i in hot
        c.rect(x0, y, x0 + w, y + 52, color if on else CARD, 6, a, outline=color if on else FAINT)
        c.text(x0 + w / 2, y + 34, f"{CODE[i]:02x}", 21, "monob", "#FFFFFF" if on else INK, a, color if on else CARD, "ms")
        c.text(x0 + w / 2, y + 74, str(i), 16, "regular", SOFT, a, anchor="ms")


def title(c, t, at):
    c.text(64, 176, "Third visit, new tier", 76, "display", INK, ease(t, 0))
    c.text(68, 230, "How guillotine-silk promotes a loop while it runs", 28, "medium", SOFT, ease(t, 0.3))
    a = ease(t, 0.8)
    strip(c, 316, tuple(range(2, 13)) if t > 2 else (), TEAL, a=a)
    c.text(64, 450, "i = 0;  do { i += 1 } while (100 > i);  return i", 27, "mono", INK, ease(t, 1.2))
    c.text(64, 500, "21 bytes. The highlighted loop runs 100 times.", 24, "medium", SOFT, ease(t, 2))
    c.source("Bytecode from the unit test loopAgreesAcrossTiers in src/tests.silk")


def path(c, t, at):
    c.heading("The path of one request", t, "guillotine-silk-bench --workload loop.json --mode cold")
    top = [("benchMain", "read arguments", 0.2), ("prepare", "charge 21,000", 1.0), ("invokeMode", "find the code", 2.2),
           ("execute", "choose a tier", at[1])]
    for i, (n, d, s) in enumerate(top):
        a, x = ease(t, s), 64 + 300 * i
        c.rect(x, 170, x + 252, 266, CARD, 12, a, outline=INK)
        c.text(x + 126, 212, n, 25, "monob", INK, a, CARD, "ms")
        c.text(x + 126, 244, d, 20, "regular", SOFT, a, CARD, "ms")
        if i:
            c.arrow((x - 44, 218), (x - 6, 218), SOFT, 3, a)
    a = ease(t, at[1] + 0.5)
    c.line([(1090, 270), (1090, 320), (290, 320)], SOFT, 3, a)
    for x, n, color, lines, s in [(64, "runT0", TEAL, ["One opcode at a time.", "Counts visits to each JUMPDEST."], at[1] + 0.8),
                                  (676, "runT1", RED, ["Runs a compiled schedule.", "Checks gas once per block."], at[1] + 1.8)]:
        b = ease(t, s)
        c.arrow((x + 226, 320), (x + 226, 366), SOFT, 3, b)
        c.rect(x, 372, x + 540, 540, CARD, 14, b, outline=color, w=4)
        c.text(x + 28, 420, n, 31, "monob", INK, b, CARD)
        c.text(x + 512, 420, "Tier 0" if n == "runT0" else "Tier 1", 24, "bold", color, b, CARD, "rs")
        for k, line in enumerate(lines):
            c.text(x + 28, 466 + 36 * k, line, 23, "regular", SOFT, b, CARD)
    b = ease(t, at[1] + 2.6)
    c.arrow((608, 456), (672, 456), AMBER, 5, b)
    c.source("Source: src/bench.silk, src/tx.silk, src/vm.silk")


def proof(c, t, at):
    c.heading("A jump target must be proven", t, "isJumpdest looks back up to 32 bytes for a PUSH whose data could cover the target")
    k = 0 if t < 1.0 else 1 if t < at[1] else 2
    strip(c, 168, (2,), TEAL, last=8, w=84)
    marks = {1: ("1 back: 00 is not a PUSH", 1), 2: ("2 back: 60 is PUSH1, whose data is 1 byte. It cannot reach.", 0)}
    if k:
        text, i = marks[k]
        x = 64 + i * 87
        c.rect(x, 168, x + 84, 220, None, 6, outline=AMBER, w=5)
        c.text(64, 296, text, 25, "medium", INK)
    a = ease(t, at[1] + 1.4)
    c.text(64, 338, "So byte 2 starts an instruction. The jump is legal.", 25, "bold", TEAL, a)
    excerpt(c, "backstep", 64, 372, hot=(2,) if k else (), w=760, lead=28)
    c.source("PUSHn is byte 0x5f + n. d is the distance back from the target.")


def visits(c, t, at):
    c.heading("visit counts arrivals at byte 2", t)
    log = RUNS["adaptive"]["visits"]
    starts = [0.3, 1.9, at[1] + 0.2]
    for i, v in enumerate(log):
        a, x = ease(t, starts[i]), 64 + 392 * i
        color = RED if i == 2 else TEAL
        c.rect(x, 134, x + 368, 296, CARD, 14, a, outline=color, w=4 if i == 2 else 2)
        c.text(x + 26, 184, f"Visit {i + 1}", 32, "bold", INK, a, CARD)
        c.text(x + 26, 226, f"i = {v['stack'][0]}   gas left {v['gas']:,}", 21, "regular", SOFT, a, CARD)
        c.text(x + 26, 268, ["leave a tag", "bump the tag", "compile the region"][i], 25, "medium", INK, a, CARD)
        if i:
            c.arrow((x - 22, 215), (x - 2, 215), SOFT, 3, a)
    hot = (2, 3) if t >= starts[1] and t < at[1] else (1,) if t >= at[1] else ()
    excerpt(c, "visit", 64, 318, hot=hot, lead=26, w=560)
    excerpt(c, "compile", 64, 516, ease(t, at[1] + 0.8), 19, 26, w=960, hot=(0,))
    c.text(652, 380, "The low 16 bits hold the byte offset.", 23, "medium", INK, ease(t, 1.0))
    c.text(652, 418, "The high bits hold the visit count.", 23, "medium", INK, ease(t, 1.3))
    c.text(652, 456, "131072 is two visits.", 23, "medium", INK, ease(t, at[1]))


def compiled(c, t, at):
    c.heading("region turns 8 opcodes into 5 items", t)
    items = ITEMS[:5]
    names = ["BEGIN", "PUSH+ADD", "DUPn", "PUSH+GT", "PUSH+JUMPI"]
    assert [i["h"] for i in items] == names
    x = 64
    for i, it in enumerate(items):
        a = ease(t, 0.5 + 0.5 * i)
        n = len(it["ops"])
        w = 220
        for k, op in enumerate(it["ops"]):
            c.rect(x, 134 + 50 * k, x + w, 176 + 50 * k, CARD, 8, outline=TEAL)
            c.text(x + w / 2, 163 + 50 * k, op, 21, "medium", INK, anchor="ms")
        c.arrow((x + w / 2, 134 + 50 * n), (x + w / 2, 264), SOFT, 3, a)
        hot = i == 0 and t >= at[1]
        c.rect(x, 270, x + w, 344, RED, 10, a, outline=AMBER if hot else None, w=5)
        c.text(x + w / 2, 303, it["h"], 23, "bold", "#FFFFFF", a, RED, "ms")
        sub = ["29 gas, stack 1+", "add 1", "copy top", "compare 100", "to byte 2"][i]
        c.text(x + w / 2, 331, sub, 18, "medium", "#FFFFFF", a, RED, "ms")
        x += 233
    if t < at[1]:
        excerpt(c, "fuse", 64, 376, w=1152, hot=(2,), size=21, lead=36)
    else:
        excerpt(c, "begin", 64, 376, w=1152, hot=(1, 2), size=21, lead=34)
    c.source("Item names shortened. JUMPDEST costs 1, JUMPI 10, the other six 3 each: 29.")


def tier1(c, t, at):
    c.heading("runT1 finishes the job", t)
    p = ease(t, 0.3, 3.0)
    i = 2 + round(98 * p)
    c.text(64, 158, "Loop iterations", 23, "medium", SOFT)
    sx = 1152 / 100
    c.rect(64, 176, 64 + 2 * sx, 236, TEAL, 3)
    c.rect(64 + 2 * sx + 3, 176, 64 + sx * max(i, 2.4), 236, RED, 3)
    c.text(64, 270, "2 in Tier 0", 22, "medium", INK)
    c.text(1216, 270, f"{i - 2} in Tier 1", 22, "medium", INK, anchor="rs")
    a = ease(t, at[1])
    c.text(64, 344, "After the loop", 23, "medium", SOFT, a)
    for k, s in enumerate(["BEGIN", "PUSH+MSTORE", "PUSH", "PUSH", "SLOW RETURN"]):
        x = 64 + 233 * k
        c.rect(x, 360, x + 220, 416, RED if k < 4 else INK, 10, a)
        c.text(x + 110, 396, s, 21, "bold", "#FFFFFF", a, RED if k < 4 else INK, "ms")
    b = ease(t, at[1] + 0.8)
    for k, (n, v) in enumerate([("gas_used", "23,918"), ("output", "100"), ("opcodes", "806")]):
        x = 64 + 392 * k
        c.rect(x, 446, x + 368, 560, CARD, 12, b, outline=FAINT)
        c.text(x + 24, 484, n, 21, "mono", SOFT, b, CARD)
        c.text(x + 24, 536, v, 40, "bold", INK, b, CARD)
    c.source("Values from EthereumJS 10.2.0 running the same file. The Silk build was not run here.")


def bars(c, t, rows, y0, step, x0, scale, start=0.3):
    for i, (name, v, color, bold) in enumerate(rows):
        y, g = y0 + step * i, ease(t, start + 0.25 * i, 0.8)
        c.text(x0 - 20, y + 31, name, 24, "bold" if bold else "medium", INK, anchor="rs")
        c.rect(x0, y, x0 + v * scale * g, y + 44, color, 5)
        c.text(x0 + v * scale * g + 14, y + 32, f"{v:,}", 26, "bold", INK, g)


def modelled(c, t, at):
    c.heading("Dispatches for this loop", t, "Lower means less interpreter overhead for the same 806 opcodes")
    d = {m: r["dispatches"] for m, r in RUNS.items()}
    bars(c, t, [("Tier 0 only", d["tier0"], TEAL, False), ("Adaptive", d["adaptive"], RED, True),
                ("Tier 1 only", d["tier1"], RED, False)], 184, 92, 260, 1.02)
    a = ease(t, 1.6)
    c.text(64, 502, "Adaptive: 17 in Tier 0, then 98 loops × 5 items, then 5 to finish.", 25, "medium", INK, a)
    c.text(64, 540, "17 + 490 + 5 = 512", 25, "bold", INK, a)
    c.source("Counted by model.py, our model of the source at 832d05c. Not a measurement of the Silk build.")


def published(c, t, at):
    c.heading("The project's own profiles agree", t, "Warm benchmark workloads, published counts")
    c.rect(64, 146, 84, 166, TEAL, 4)
    c.text(94, 164, "EVM opcodes", 20, "medium", INK)
    c.rect(250, 146, 270, 166, RED, 4)
    c.text(280, 164, "dispatches", 20, "medium", INK)
    for i, (name, ops, disp) in enumerate(PROFILES):
        y = 192 + 122 * i
        c.text(290, y + 52, name, 24, "medium", INK, anchor="rs")
        for k, (v, color) in enumerate([(ops, TEAL), (disp, RED)]):
            g = ease(t, 0.3 + 0.25 * i + 0.15 * k, 0.8)
            c.rect(310, y + 43 * k, 310 + v * 0.0195 * g, y + 40 + 43 * k, color, 5)
            c.text(310 + v * 0.0195 * g + 14, y + 29 + 43 * k, f"{v:,}", 24, "bold", INK, g)
    a = ease(t, at[1])
    c.text(64, 574, "Zig still wins loop_arithmetic in both modes of both published runs.", 23, "bold", INK, a)
    c.source("Source: BENCHMARKS.md, Verification and profiles")


VIDEO = Video("engineering", "guillotine-silk: how a loop changes tier", [
    Scene(title, "Here is a 21-byte loop. We follow it through guillotine-silk's two tiers."),
    Scene(path,
          "benchMain loads the file, prepare charges 21,000 gas, and invokeMode finds the code.",
          "execute picks a tier. New code starts in runT0, and hot code moves to runT1."),
    Scene(proof,
          "Before the first jump back, Tier 0 proves that byte 2 is an instruction.",
          "No PUSH before it has enough data to cover it."),
    Scene(visits,
          "Each arrival at the JUMPDEST is counted. The first two only update a tag.",
          "The third compiles the loop, before that visit is charged any gas."),
    Scene(compiled,
          "One pass fuses pairs of opcodes. Eight opcodes become five items.",
          "BEGIN checks the stack and charges the block's 29 gas in one step."),
    Scene(tier1,
          "Tier 1 runs the other 98 iterations from that schedule.",
          "RETURN leaves through slowOp. An independent EVM gives this gas and output."),
    Scene(modelled, "Our model of the source counts 806 dispatches in Tier 0, but 512 with promotion."),
    Scene(published,
          "The project's profiles show the same pattern: fibonacci falls from 18,018 to 6,015.",
          "Fewer dispatches is not the whole story: Zig still wins loop_arithmetic."),
])
