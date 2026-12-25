"""Cost of finding one divergence, three ways, on identical inputs.
usage: scale.py OUT_DIR WORKLOAD_DIR SYNTH_DIR [SAMPLES] [NAME...]   (the name "hooks" times unused hooks)

 today   original --trace: full NDJSON, Tier 0 only. It cannot trace the faulty tier at all, so
         its cost is a lower bound for a job it cannot finish.
 lines   the best small step on today's design: one NDJSON line per shared arrival from both
         tiers, streamed into cmp without touching the disk.
 flight  the recorder, including every replay."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

out, loads, synth = map(Path, sys.argv[1:4])
samples = int(sys.argv[4]) if len(sys.argv) > 4 else 5
names = sys.argv[5:] or ["factorial", "uniswap_v3_pool", "erc20_transfer", "burntpix", "snailtracer", "onchain_lm_v2",
                         "deep_stack", "straight_line", "late_memory", "out_of_gas", "parent_memory", "log_only", "hooks"]
LIMIT = 90


def flight(path, *extra):
    r = subprocess.run([out / "flight", "--workload", path, *map(str, extra)], capture_output=True, text=True, timeout=300)
    return json.loads(r.stdout)


def late_fault(path):
    """The last execution of a common handler whose corruption reaches a shared event."""
    kinds = [3, 1] if "memory" in path.stem or path.stem == "log_only" else [1]
    best = None
    for kind in kinds:
        for h in (129, 105) if kind == 3 else (138, 39, 20, 77, 79, 1, 2, 3, 104, 113, 146, 145, 116, 21):
            hits = flight(path, "--fault-kind", 1, "--fault-handler", h, "--fault-nth", 0)["fault_hits"]
            for nth in (hits, hits * 3 // 4):
                if not nth:
                    continue
                r = flight(path, "--fault-kind", kind, "--fault-handler", h, "--fault-nth", nth)
                if r["verdict"] == "diverged" and (best is None or r["event"] > best[1]["event"]):
                    best = ((kind, h, nth), r)
                if best and best[1]["event"] > 0.9 * best[1]["events"]:
                    return best  # late enough
        if best:
            return best
    return best


def shell(cmd):
    start = time.monotonic()
    try:
        r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, timeout=LIMIT)
        return time.monotonic() - start, r
    except subprocess.TimeoutExpired:
        subprocess.run(["pkill", "-f", f"{out}/original --workload"])
        return None, None


def mid(xs): return sorted(xs)[len(xs) // 2]


print("| workload | shared events | plain T1 ms | record overhead T0 / T1 | today: T0 trace | lines: both tiers + cmp | flight: locate | flight storage | right offset |")
print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
for name in names:
    if name == "hooks":
        continue
    path = next(p for p in (loads / f"{name}.json", synth / f"{name}.json") if p.exists())
    t = {b: flight(path, "--b", b, "--bench", samples) for b in (0, 1)}
    over = [t[b]["recorded_ns"] / t[b]["plain_ns"] for b in (0, 1)]
    took, r = shell(f"{out}/original --workload {path} --mode cold --trace - | wc -c")
    today = f"{int(r.stdout) / 1e6:,.1f} MB, {took * 1e3:,.0f} ms" if took else f"unfinished at {LIMIT} s"
    fault = late_fault(path)
    if not fault:
        print(f"| {name} | {t[1]['events']:,} | no visible fault found |")
        continue
    (kind, h, nth), _ = fault
    f = f"--fault-kind {kind} --fault-handler {h} --fault-nth {nth}"
    times, sizes = [], 0
    for _ in range(3 if t[1]["events"] < 10**6 else 1):
        # Counting bytes in the pipe would distort time, so sizes come from a separate run.
        took, r = shell(f"cmp <({out}/flight --workload {path} --b 0 --lines - 2>/dev/null) <({out}/flight --workload {path} --b 1 {f} --lines - 2>/dev/null)")
        times.append(took)
    if times[0]:
        r = subprocess.run([out / "flight", "--workload", path, "--b", "0", "--lines", "/dev/null"], capture_output=True, text=True)
        sizes = 2 * json.loads(r.stderr)["bytes"]
        lines = f"{sizes / 1e6:,.1f} MB, {mid(times) * 1e3:,.0f} ms"
    else:
        lines = f"unfinished at {LIMIT} s"
    runs = []
    for _ in range(3):
        start = time.monotonic()
        r = flight(path, *f.split())
        runs.append(time.monotonic() - start)
    ok = r["verdict"] == "diverged" and r["pc"] == r["truth_pc"]
    print(f"| {name} | {t[1]['events']:,} | {t[1]['plain_ns'] / 1e6:,.3f} | {over[0]:.2f}x / {over[1]:.2f}x | {today} | {lines} | "
          f"{mid(runs) * 1e3:,.0f} ms | {r['table_bytes'] / 1024:,.0f} KB | {'yes' if ok else 'NO'} (event {r['event']:,}) |", flush=True)

if "hooks" not in names:
    sys.exit()
print("\nCost of the hooks when no recording is requested: forced Tier 1, cold, median ns")
for name in ("factorial", "uniswap_v3_pool", "erc20_transfer", "snailtracer"):
    path = loads / f"{name}.json"
    n = 5 if name == "snailtracer" else 41
    a, b = [], []
    for _ in range(3):
        r = subprocess.run([out / "original", "--workload", path, "--mode", "cold", "--warmup", "3", "--min-samples", str(n),
                            "--max-samples", str(n), "--target-ms", "0"], capture_output=True, text=True,
                           env={**os.environ, "GUILLOTINE_SILK_TIER": "1"})
        a.append(json.loads(r.stdout)["median_ns"])
        b.append(flight(path, "--b", 1, "--bench", n)["plain_ns"])
    print(f"  {name:16} original {mid(a):>12,}  hooked {mid(b):>12,}  ratio {mid(b) / mid(a):.2f}")
