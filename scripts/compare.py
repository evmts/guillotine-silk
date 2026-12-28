"""Compare guillotine-silk-bench with the Zig guillotine-compare runner.

Run inside the container with NEED_BENCH=1 (see scripts/bench.sh). Every workload runs in each
mode through both runners. A row passes when workload, success, gas_used and output_hex are
identical. Set BASELINE to an earlier guillotine-silk-bench binary to time it in the same
container; the baseline must return the same gas and output.
"""

import json
import math
import os
import re
from pathlib import Path
import statistics
import subprocess
import sys

ZIG = "/tmp/bins/guillotine-compare"
SILK = "./build/guillotine-silk-bench"
KEYS = ("workload", "success", "gas_used", "output_hex")


def run(binary, engine, path, mode):
    samples = os.getenv("SAMPLES", "5")
    args = [binary, "--workload", str(path), "--engine", engine, "--mode", mode,
            "--warmup", os.getenv("WARMUP", "2"), "--min-samples", samples,
            "--max-samples", samples, "--target-ms", "0"]
    row = json.loads(subprocess.check_output(args))
    if (not isinstance(row, dict) or row.get("engine") != engine or row.get("mode") != mode
            or row.get("status") != "ok" or not isinstance(row.get("workload"), str)
            or not row["workload"] or type(row.get("success")) is not bool
            or type(row.get("gas_used")) is not int or not 0 <= row["gas_used"] < 1 << 64
            or not isinstance(row.get("output_hex"), str)
            or not re.fullmatch(r"0x(?:[a-fA-F0-9]{2})*", row["output_hex"])
            or type(row.get("median_ns")) not in (int, float)
            or not 0 < row["median_ns"] < math.inf):
        raise ValueError(f"invalid {engine} result for {path.name} {mode}: {row}")
    return row


def compare(files, mode):
    baseline = os.getenv("BASELINE")
    ratios, gains, failed = [], [], 0
    for path in files:
        zig = run(ZIG, "guillotine", path, mode)
        old = run(baseline, "guillotine-silk", path, mode) if baseline else None
        silk = run(SILK, "guillotine-silk", path, mode)
        diff = [k for k in KEYS if zig[k] != silk[k]]
        if old:
            diff += ["baseline_" + k for k in KEYS if old[k] != silk[k]]
            gains.append(old["median_ns"] / silk["median_ns"])
        failed += bool(diff)
        ratios.append(silk["median_ns"] / zig["median_ns"])
        print(mode, silk["workload"], zig["gas_used"], silk["gas_used"],
              int(zig["median_ns"]), int(silk["median_ns"]),
              int(old["median_ns"]) if old else "-",
              ",".join(diff) or "PASS", flush=True)
    if failed:
        return failed
    print(f"{mode}: median silk/zig time ratio {statistics.median(ratios):.2f}, "
          f"geomean {statistics.geometric_mean(ratios):.2f}")
    if gains:
        print(f"{mode}: median speedup over baseline {statistics.median(gains):.2f}x, "
              f"geomean {statistics.geometric_mean(gains):.2f}x")
    return failed


if __name__ == "__main__":
    files = [f for f in sorted(Path("/tmp/workloads").glob("[!.]*.json"))
             if "tx" in json.loads(f.read_bytes())]
    if len(files) != 45:
        sys.exit(f"expected 45 workloads, found {len(files)}")
    modes = sys.argv[1:] or ["cold", "warm"]
    failed = sum(compare(files, mode) for mode in modes)
    print(f"rows {len(files) * len(modes)} mismatches {failed}")
    sys.exit(bool(failed))
