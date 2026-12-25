"""Every figure shown on screen, with its primary source. verify_sources.py rechecks them."""

SHA = "832d05c9bac2050b98242f307cd9b2967b126c48"
OBSERVED = "2026-12-25"
SILK = f"https://github.com/evmts/guillotine-silk/blob/{SHA}"

STATE_TESTS = 66652
NEGATIVE_CONTROL = 1619
# README.md and BENCHMARKS.md: geometric mean of Zig time / Silk time over 45 workloads.
SPEED_VS_ZIG = {("A", "cold"): 1.077, ("A", "warm"): 0.870, ("B", "cold"): 1.023, ("B", "warm"): 0.987}
# Source archives at three commits: timestamp, lines in src/*.silk, unit tests in that README.
GROWTH = [
    ("0bddd2995b3220d278feeb7d3a30c150c8dc4ee1", "2026-12-06 05:53", 5172, 17),
    ("ce34d9a02b17459d3a44fd6133914c0575ca75d2", "2026-12-06 06:25", 5716, 19),
    (SHA, "2026-12-25 00:47", 6567, 24),
]
# registry.npmjs.org search response, "downloads.monthly", observed on OBSERVED.
NPM_MONTHLY = [("@ethereumjs/evm", 247921), ("@tevm/guillotine-mini", 648), ("@tevm/guillotine", 560)]
# BENCHMARKS.md, "Verification and profiles": warm workload, EVM opcodes, dispatches.
PROFILES = [("fibonacci", 18018, 6015), ("factorial", 18018, 8015), ("loop_arithmetic", 38920, 26634)]

# README files that make the 66,652 / 66,652 claim, at the commit that was read.
FAMILY = {
    "Zig": ("evmts/guillotine", "b3ceefa75f953820689e2cd2aa8bbbe917d2c387"),
    "C": ("evmts/guillotine-c", "ceafd3a47033ccac17c362d3a14138fe3f4fc934"),
    "Swift": ("evmts/guillotine-swift", "b00e9a82ab9079474414bcf0a1f2eb4af61c0a72"),
    "Go": ("evmts/guillotine-go", "f33d1fdd25414077cdf54b1520945540a456b0bb"),
    "Silk": ("evmts/guillotine-silk", SHA),
}

# Short excerpts shown in the videos: file, first line, and the exact text (indentation removed).
EXCERPTS = {
    "backstep": ("src/vm.silk", 217, [
        "while (d <= limit) {",
        "  var b = @cast<usize>(rb(c, at - d))",
        "  if (b >= 0x5f + d && b <= 0x7f) { return d }",
        "  d = d + 1",
        "}"]),
    "visit": ("src/vm.silk", 435, [
        "if ((tag & 65535) == key) {",
        "  if (tag >= 131072) { break }",
        "  s.visits[i] = tag + 65536",
        "  return 0",
        "}"]),
    "compile": ("src/vm.silk", 446, [
        "if (seen == 2) { return compileRegion(observed, s, f.code, f.codeLen, pc) }"]),
    "fuse": ("src/analysis.silk", 427, [
        "} else if (small && fusable(after) && valid(&p, after)) {",
        "  use(&mut p, after)",
        "  emit(&mut p, H_IMM + binIndex(after), 0, imm.a)"]),
    "begin": ("src/vm.silk", 1165, [
        "var depth = @cast<u64>(depthOf(base, sp))",
        "if ((@cast<u64>(depth) - (a)) > shr(b, 20)) { return FAIL }",
        "gas = gsub(gas, @cast<i64>(b & 0xfffff))",
        "if (gas < 0) { return FAIL }"]),
}
