"""Accuracy of the flight recorder on seeded faults, with negative controls.
usage: evaluate.py FLIGHT_DIR WORKLOAD_DIR SYNTH_DIR CASES [SEED]

A fault corrupts one execution of one Tier 1 handler. The recorder never sees where: the injected
offset is only used here, for scoring. Exit status 1 means a control or a detection failed."""
import collections
import json
import random
import subprocess
import sys
from pathlib import Path

folder, loads, synth, cases = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4])
rng = random.Random(int(sys.argv[5]) if len(sys.argv) > 5 else 4009)
JUMPS = {107, 108, 120, 121, 122, 123, 124, 125, 133, 140, 141, 142, 144}
KINDS = {1: "result bit", 2: "gas -1", 3: "memory bit", 4: "2nd stack word", 5: "jump not taken"}
SLOW = {"snailtracer", "burntpix", "onchain_lm_v2"}


def flight(path, *extra, binary="flight"):
    r = subprocess.run([folder / binary, "--workload", path, *map(str, extra)], capture_output=True, text=True, timeout=300)
    if r.returncode == 77:
        return None
    if r.returncode not in (0, 3, 4):
        raise SystemExit(f"{path} {extra}: status {r.returncode} {r.stderr}")
    return json.loads(r.stdout)


def judge(r):
    """exact, block, silent, missed or wrong."""
    if r["verdict"] == "same":
        return "silent"
    if r["verdict"] == "unlocated":
        return "missed"
    inside = r["depth"] == r["truth_depth"] and r["start"] <= r["truth_event"] < r["event"]
    if inside and r.get("pc") == r["truth_pc"]:
        return "exact"
    if inside and r["why"] == "gas" and r["block_pc"] <= r["truth_pc"] <= r["pc"]:
        return "block"
    return "wrong"


files = [p for p in sorted(loads.glob("*.json")) if p.stem != "manifest"] + sorted(synth.glob("*.json"))
usable, skipped, false_alarms = [], [], 0
for p in files:
    ok = True
    for b in (1, 2, 0):
        r = flight(p, "--b", b)
        if r is None:
            ok = False
            break
        if r["verdict"] != "same":
            false_alarms += 1
            print("FALSE ALARM", p.stem, b, r)
    (usable if ok else skipped).append(p)
print(f"negative controls: {3 * len(usable)} fault-free pairs, {false_alarms} false alarms; "
      f"skipped {len(skipped)}: {' '.join(p.stem for p in skipped)}")

# Which handlers run, and how often?
sites = []
for p in usable:
    if p.stem in SLOW:
        continue
    for h in range(147):
        r = flight(p, "--fault-kind", 1, "--fault-handler", h, "--fault-nth", 0)
        if r["fault_hits"] and h not in (0, 115):
            sites.append((p, h, r["fault_hits"]))
print(f"{len(sites)} executed (workload, handler) pairs, {len({h for _, h, _ in sites})} distinct handlers")

plan = []
for _ in range(cases):
    p, h, hits = rng.choice(sites)
    kind = rng.choice([1, 2, 3, 4] + ([5, 5] if h in JUMPS else []))
    plan.append((p, h, kind, rng.choice([1, hits, rng.randint(1, hits)])))
table, today, worst = collections.defaultdict(collections.Counter), collections.Counter(), []
for p, h, kind, nth in plan:
    r = flight(p, "--fault-kind", kind, "--fault-handler", h, "--fault-nth", nth)
    if "truth_pc" not in r:
        table[kind]["not reached"] += 1
        continue
    v = judge(r)
    table[kind][v] += 1
    if v in ("wrong", "missed"):
        worst.append((p.stem, h, kind, nth, r))
    if v != "silent":
        today["outcome differs" if r["outcome"] == "differs" else "outcome identical"] += 1
columns = ["exact", "block", "wrong", "missed", "silent", "not reached"]
print(f"{'fault':16}" + "".join(f"{c:>12}" for c in columns))
total = collections.Counter()
for k in sorted(table):
    total += table[k]
    print(f"{KINDS[k]:16}" + "".join(f"{table[k][c]:12}" for c in columns))
print(f"{'all':16}" + "".join(f"{total[c]:12}" for c in columns))
print("of the located divergences, today's status/gas/output comparison sees", dict(today))
for w in worst[:10]:
    print("  ", w)

# What each mutant must be blamed on: a handler, or for a gas error a byte pattern in the block.
EXPECT = {"divisor_shift": 143, "dup_dup_order": 140, "mask_wide": 126, "pair_rotate": 145, "sar_fill_lost": 136,
          "slot_sub_adds": 146, "swap_pop_gas": None}


def right(name, r, path):
    """True, False, or None when the blamed code was created at run time and is not in the file."""
    if EXPECT[name] is not None:
        return r.get("handler") == EXPECT[name]
    codes = [bytes.fromhex(a["code"][2:]) for a in json.loads(path.read_text())["accounts"]]
    spans = [c[r["block_pc"]:r["pc"] + 2] for c in codes]
    if any(0x90 <= x <= 0x9f and y == 0x50 for s in spans for x, y in zip(s, s[1:])):
        return r["why"] == "gas"
    return False if any(s[:1] == b"\x5b" for s in spans) else None


print("source-level mutants (no injection, no ground truth in the binary):")
for binary in sorted(folder.glob("flight-*")):
    if binary.suffix:
        continue
    found = collections.Counter()
    seen, marks = 0, collections.Counter()
    for p in usable:
        r = flight(p, binary=binary.name)
        if r["verdict"] == "same":
            continue
        seen += r["outcome"] == "differs" if "outcome" in r else 1
        found[(r["why"], r["handler"]) if r["verdict"] == "diverged" else "unlocated"] += 1
        marks[right(binary.name[7:], r, p)] += 1
    print(f"  {binary.name[7:]:14} diverging workloads {sum(found.values()):3}, outcome differs in {seen:3}, "
          f"blame right {marks[True]}, wrong {marks[False]}, unchecked {marks[None]}: {dict(found)}")
sys.exit(bool(false_alarms or total["missed"]))
