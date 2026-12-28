"""Writes a hooked copy of guillotine-silk's src/ for the flight recorder. Upstream is not edited.
Every edit must match exactly once, so a changed upstream fails loudly.
usage: overlay.py SRC OUT [MUTANT]"""
import sys
from pathlib import Path

HOOKS = {
    "vm.silk": [
        ("import observe\n", "import observe\nimport flight\n"),
        # Tier 0: the state before each opcode, after the promotion check.
        ("      observe.step(pc, h, gas, @cast<u64>(o.cost), f.depth, base, depthOf(base, sp), f.memSize, w.refund)\n",
         "      flight.step(w.refund, pc, h, gas, f.depth, base, depthOf(base, sp), f.mem, f.memSize)\n"),
        # Tier 1: the state before each scheduled item, with the cached top word spilled.
        ("    if (observed) { observe.dispatch(h) }\n", ""),
        ("    var next = top\n    var target = n + 1\n",
         "    if (observed && (h == 115 || flight.busy())) {\n      pt(sp, 1, top)\n"
         "      flight.item(w.refund, f.code, n, items, ip - 1, h, gas, f.depth, base, depthOf(base, sp), f.mem, f.memSize)\n    }\n"
         "    var next = top\n    var target = n + 1\n"),
        # Fault injection after a handler, for the experiment's controlled divergences only.
        ("    if (target <= n) {\n      var at = r32(map, target)\n",
         "    if (observed && flight.busy()) {\n      var kind = flight.fault(h, f.depth)\n"
         "      if (kind == 1) { next.a = next.a ^ 1 }\n"
         "      if (kind == 2) { gas = gas - 1 }\n"
         "      if (kind == 3 && f.memSize != 0) { wb(f.mem, f.memSize - 1, rb(f.mem, f.memSize - 1) ^ 1) }\n"
         "      if (kind == 4 && depthOf(base, sp) > 1) {\n        var low = pk(sp, 2)\n        low.d = low.d ^ 1\n        pt(sp, 2, low)\n      }\n"
         "      if (kind == 5) { target = n + 1 }\n    }\n"
         "    if (target <= n) {\n      var at = r32(map, target)\n"),
        # Operations that consume stack words into state, logs or other frames.
        ("  var fork = w.fork\n  var meH = f.me\n",
         "  var fork = w.fork\n  if (observed && (h == 0x55 || h == 0x5d || (h >= 0xa0 && h <= 0xf2) || h == 0xf4 || h == 0xf5 || h == 0xfa || h == 0xff)) {\n"
         "    flight.effect(w.refund, f.depth, @cast<usize>(b), st, sp, f.mem, f.memSize)\n  }\n  var meH = f.me\n"),
        # Frame boundaries.
        ("  f.resume = 0\n  f.sched = @cast<*Schedule>(0)\n",
         "  f.resume = 0\n  f.sched = @cast<*Schedule>(0)\n"
         "  if (observed) { flight.enter(f.depth, f.gas, f.input, f.inputLen, f.code, ((f.owner == 0) ? n : 0), w.refund) }\n"),
        ("  if (step == HALT) { return CallResult { .status = f.status, .gas = f.gas, .out = f.out } }\n  return failed()\n",
         "  if (step == HALT) {\n    if (observed) { flight.leave(f.depth, f.status, f.gas, f.out.p, f.out.n, w.logs, w.logsLen, w.refund) }\n"
         "    return CallResult { .status = f.status, .gas = f.gas, .out = f.out }\n  }\n"
         "  if (observed) { flight.leave(f.depth, 0, 0, emptyBytes(), 0, w.logs, 0, w.refund) }\n  return failed()\n"),
    ],
    "analysis.silk": [
        # A side table maps every schedule item back to its byte offset.
        ("alloc(arena, (3 * n + 16) * 8)", "alloc(arena, (3 * n + 16) * 12)"),
        ("    var op = @cast<u64>(rb(code, pc))\n    if (!eager && pc != start && op == 0x5b) {\n",
         "    var op = @cast<u64>(rb(code, pc))\n"
         "    var origin = @cast<*u32>(p.items) + 2 * (3 * n + 16)\n"
         "    if (p.out >= 3 * n + 16) { base.fatal(\"origin overflow\") }\n    w32(origin, p.out, @cast<u32>(pc))\n    if (p.out + 1 < 3 * n + 16) { w32(origin, p.out + 1, @cast<u32>(pc)) }\n"
         "    if (!eager && pc != start && op == 0x5b) {\n"),
    ],
    "bench.silk": [
        ("fn setup(w: &mut World, root: *J,", "pub fn setup(w: &mut World, root: *J,"),
        ("fn call(observed: bool,", "pub fn call(observed: bool,"),
    ],
}

# Source-level compiler bugs, each breaking only the scheduled tier: file, old, new.
MUTANTS = {
    "slot_sub_adds": ("vm.silk", "pt(sp, k, word.sub(pk(sp, k), word.from64(b)))", "pt(sp, k, word.add(pk(sp, k), word.from64(b)))"),
    "sar_fill_lost": ("vm.silk", "next = U256 { .a = low, .b = fill, .c = fill, .d = fill }", "next = U256 { .a = low, .b = fill, .c = fill, .d = 0 }"),
    "dup_dup_order": ("vm.silk", "((h == 140) ? word.lt(y, x)", "((h == 140) ? word.lt(x, y)"),
    "mask_wide": ("vm.silk", ".c = x.c & 0xffffffff, .d = 0 }", ".c = x.c, .d = 0 }"),
    "divisor_shift": ("vm.silk", "word.dividePrepared(top, rw(items, ip), a, rw(items, up(ip, 1)), false)", "word.dividePrepared(top, rw(items, ip), a & 31, rw(items, up(ip, 1)), false)"),
    "swap_pop_gas": ("analysis.silk", "      use(&mut p, nb)\n      emit(&mut p, H_SWAP_POP,", "      emit(&mut p, H_SWAP_POP,"),
    "pair_rotate": ("vm.silk", "        next = word.add(pk(sp, 2), top)\n        pt(sp, 2, top)\n", "        next = word.add(pk(sp, 2), top)\n"),
}

if __name__ == "__main__":
    src, out = map(Path, sys.argv[1:3])
    out.mkdir(parents=True, exist_ok=True)
    edits = {k: list(v) for k, v in HOOKS.items()}
    if len(sys.argv) > 3:
        name, old, new = MUTANTS[sys.argv[3]]
        edits.setdefault(name, []).append((old, new))
    for path in src.glob("*.silk"):
        text = path.read_text()
        for old, new in edits.get(path.name, []):
            if text.count(old) != 1:
                sys.exit(f"{path.name}: {text.count(old)} matches for {old!r}")
            text = text.replace(old, new)
        (out / path.name).write_text(text)
