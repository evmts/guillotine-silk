"""Fast regression tests. usage: test_flight.py OUT_DIR BASE_SRC SYNTH_DIR"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

out, src, synth = map(Path, sys.argv[1:])
here = Path(__file__).parent
passed = 0


def check(name, ok, detail=""):
    global passed
    if not ok:
        sys.exit(f"FAIL {name} {detail}")
    passed += 1
    print("ok", name)


def flight(name, *extra):
    r = subprocess.run([out / "flight", "--workload", synth / f"{name}.json", *map(str, extra)], capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout)


def located(name, kind, handler, nth, pc, why):
    code, r = flight(name, "--fault-kind", kind, "--fault-handler", handler, "--fault-nth", nth)
    check(f"{name}: kind {kind} handler {handler} at execution {nth}",
          code == 3 and (r["pc"], r["why"]) == (pc, why) and r["pc"] == r["truth_pc"], r)
    return r


# The project's own unit tests, on the translated source and again with the hooks in place.
for name in ("original-tests", "hooked-tests"):
    r = subprocess.run([out / name], capture_output=True, text=True)
    check(f"{name}: 24 upstream unit tests", r.returncode == 0 and r.stdout.count("ok ") == 24, r.stderr)
for path in sorted(synth.glob("*.json")):
    for tier in (0, 1, 2):
        code, r = flight(path.stem, "--b", tier)
        check(f"{path.stem}: control against tier {tier}", code == 0 and r["verdict"] == "same", r)
# Corrupted memory is read, or logged, only after a long loop. The write must be blamed.
located("late_memory", 3, 129, 1, 3, "memory")
located("log_only", 3, 129, 1, 3, "memory")
# The parent's write is blamed although a child frame ran 200,000 events in between.
r = located("parent_memory", 3, 129, 1, 3, "memory")
check("parent_memory: blamed frame is the parent", r["depth"] == 1 and r["events"] > 200_000, r)
# Arming a fault that never fires is a control for the scoring itself.
code, r = flight("out_of_gas", "--fault-kind", 1, "--fault-handler", 138, "--fault-nth", 1)
check("unreached fault reports no divergence", code == 0 and r["fault_hits"] == 0, r)
with tempfile.TemporaryDirectory() as tmp:
    changed = Path(tmp) / "src"
    changed.mkdir()
    for p in src.glob("*.silk"):
        (changed / p.name).write_text(p.read_text().replace("observe.dispatch(h)", "observe.dispatched(h)"))
    r = subprocess.run([sys.executable, "-I", here / "overlay.py", changed, Path(tmp) / "out"], capture_output=True, text=True)
    check("overlay refuses a changed upstream", r.returncode != 0 and "0 matches" in r.stderr, r.stderr)
print(passed, "passed")
