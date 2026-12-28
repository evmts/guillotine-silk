"""Is the translated original faithful? Compare it with figures the project published from the
official toolchain (BENCHMARKS.md): settled gas per workload, and opcode and dispatch counts.
usage: check_port.py MAIN_BINARY BENCHMARKS.md WORKLOAD_DIR"""
import json
import re
import subprocess
import sys
from pathlib import Path

binary, notes, loads = sys.argv[1:]
text = Path(notes).read_text()
gas = {m[1]: int(m[2].replace(",", "")) for m in
       re.finditer(r"^\| `(\w+)` \| ([\d,]+) \| [\d.,]+ \| [\d.,]+ \| [\d.,]+ \| [\d.,]+ \| [\d.,]+ \| [\d.,]+ \|$", text, re.M)}
assert len(gas) == 45, len(gas)
match = skipped = bad = 0
for name, want in sorted(gas.items()):
    for mode in ("cold", "warm"):
        r = subprocess.run([binary, "--workload", f"{loads}/{name}.json", "--mode", mode, "--warmup", "0",
                            "--min-samples", "1", "--max-samples", "1", "--target-ms", "0"], capture_output=True, text=True)
        if r.returncode == 77:
            skipped += 1
            continue
        r.check_returncode()
        got = json.loads(r.stdout)["gas_used"]
        match += got == want
        bad += got != want
        if got != want:
            print("GAS", name, mode, got, want)
print(f"published gas: {match} match, {bad} differ, {skipped} skipped (native precompiles not built)")
profiles = 0
for m in re.finditer(r"^\| (\w+) \| ([\d,]+) \| ([\d,]+) \| ([\d,]+) (\w+) \|$", text, re.M):
    p = json.loads(subprocess.check_output([binary, "--workload", f"{loads}/{m[1]}.json", "--mode", "warm", "--trace-profile", "-"]))
    profiles += 1
    want = [int(m[i].replace(",", "")) for i in (2, 3, 4)]
    got = [p["total_evm_ops"], p["total_dispatches"], dict(p["top_fusions"]).get(m[5])]
    print("profile", m[1], "published", want, "translated", got, "MATCH" if want == got else "DIFFER")
    bad += want != got
if not profiles:
    sys.exit("no published profile rows matched")
sys.exit(bool(bad or skipped))
