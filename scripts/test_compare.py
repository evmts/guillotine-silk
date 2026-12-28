"""Offline tests for the parity gate in compare.py: python3 scripts/test_compare.py

The whole script runs as a process against two stub runners that replay canned rows, so the
tests need no container, EVM build or workload download. Only its /tmp paths are redirected.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).with_name("compare.py").read_text()

# Replays <runner>.rows/<mode>/<workload file>. An unknown flag or a missing row is an error.
RUNNER = """#!/bin/sh
echo "$*" >> "$0.log"
while [ $# -gt 0 ]; do
  case $1 in
    --workload) file=${2##*/} ;;
    --mode) mode=$2 ;;
    --engine|--warmup|--min-samples|--max-samples|--target-ms) ;;
    *) exit 64 ;;
  esac
  shift 2
done
cat "$0.rows/$mode/$file" || exit 1
[ ! -e "$0.rows/$mode/$file.crash" ]
"""


class CompareTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.workloads = self.root / "workloads"
        self.workloads.mkdir()
        for i in range(45):
            (self.workloads / f"w{i:02}.json").write_text('{"tx": {}}')
        # Neither of these is a workload.
        (self.workloads / "manifest.json").write_text('{"workloads": []}')
        (self.workloads / "._w00.json").write_bytes(b"\xff")
        self.zig = self.runner("bins/guillotine-compare", "guillotine", 200)
        self.silk = self.runner("build/guillotine-silk-bench", "guillotine-silk", 100)
        for path in ("/tmp/workloads", "/tmp/bins/guillotine-compare"):
            self.assertIn(f'"{path}"', SOURCE, "a path the tests must redirect has moved")
        self.script = self.root / "compare.py"
        self.script.write_text(SOURCE.replace('"/tmp/', f'"{self.root}/'))

    def runner(self, name, engine, ns):
        binary = self.root / name
        binary.parent.mkdir(exist_ok=True)
        binary.write_text(RUNNER)
        binary.chmod(0o755)
        for mode in ("cold", "warm"):
            rows = Path(f"{binary}.rows", mode)
            rows.mkdir(parents=True)
            for i in range(45):
                row = {"status": "ok", "engine": engine, "workload": f"w{i:02}", "mode": mode,
                       "success": i != 7, "gas_used": 21000 + i, "output_hex": f"0x{i:064x}",
                       "samples": 5, "median_ns": ns, "mean_ns": ns, "min_ns": ns, "p95_ns": ns}
                (rows / f"w{i:02}.json").write_text(json.dumps(row))
        return binary

    def alter(self, binary, mode, name, /, **fields):
        path = Path(f"{binary}.rows", mode, name + ".json")
        path.write_text(json.dumps(json.loads(path.read_text()) | fields))

    def compare(self, *modes, **env):
        keep = {k: v for k, v in os.environ.items() if k not in ("BASELINE", "SAMPLES", "WARMUP")}
        return subprocess.run([sys.executable, str(self.script), *modes], cwd=self.root,
                              env=keep | env, capture_output=True, text=True, timeout=60)

    def verdicts(self, result):
        """{(mode, workload): verdict} from the per-workload rows."""
        rows = [line.split() for line in result.stdout.splitlines()]
        return {(r[0], r[1]): r[-1] for r in rows if r[0] in ("cold", "warm")}

    def assert_only_mismatch(self, result, row, verdict):
        self.assertEqual(result.returncode, 1, result.stderr)
        verdicts = self.verdicts(result)
        self.assertEqual(len(verdicts), 90)
        self.assertEqual({k: v for k, v in verdicts.items() if v != "PASS"}, {row: verdict})
        self.assertIn("rows 90 mismatches 1\n", result.stdout)
        self.assertNotIn(f"{row[0]}: median", result.stdout)

    def test_identical_outcomes_pass_in_both_modes(self):
        # The runners differ in time, and w07 fails in both: neither is a parity difference.
        result = self.compare(SAMPLES="9", WARMUP="3")
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = {(mode, f"w{i:02}"): "PASS" for mode in ("cold", "warm") for i in range(45)}
        self.assertEqual(self.verdicts(result), expected)
        self.assertIn("rows 90 mismatches 0\n", result.stdout)
        self.assertIn("cold: median silk/zig time ratio 0.50, geomean 0.50\n", result.stdout)
        for binary, engine in ((self.zig, "guillotine"), (self.silk, "guillotine-silk")):
            calls = Path(f"{binary}.log").read_text().splitlines()
            self.assertEqual(len(calls), 90)
            for call in calls:
                args = call.split()
                flags = dict(zip(args[::2], args[1::2]))
                self.assertEqual(flags["--engine"], engine)
                self.assertEqual((flags["--warmup"], flags["--min-samples"],
                                  flags["--max-samples"]), ("3", "9", "9"))

    def test_one_consensus_difference_fails_the_run(self):
        # A cold mismatch must survive the clean warm pass that follows it.
        for mode, name, field, value in (
                ("cold", "w00", "gas_used", 21001),
                ("warm", "w44", "output_hex", "0x"),
                ("cold", "w07", "success", True),
                ("warm", "w20", "workload", "other")):
            with self.subTest(field=field):
                path = Path(f"{self.silk}.rows", mode, name + ".json")
                original = path.read_text()
                self.alter(self.silk, mode, name, **{field: value})
                row = (mode, value if field == "workload" else name)
                result = self.compare()
                path.write_text(original)
                self.assert_only_mismatch(result, row, field)

    def test_a_row_with_several_differences_counts_once(self):
        self.alter(self.silk, "warm", "w03", success=False, gas_used=1, output_hex="0x")
        self.assert_only_mismatch(self.compare(), ("warm", "w03"), "success,gas_used,output_hex")

    def test_an_invalid_runner_row_aborts_the_comparison(self):
        # A malformed row must abort, even for values like 1 == True.
        for binary in (self.zig, self.silk):
            for field, value in (("status", "error"), ("engine", "revm"), ("mode", "warm"),
                                 ("success", 1), ("gas_used", True), ("gas_used", 21001.0),
                                 ("gas_used", 21001.5), ("gas_used", -1), ("gas_used", 1 << 64),
                                 ("output_hex", []), ("output_hex", "0x1"), ("output_hex", "0xzz"),
                                 ("workload", None), ("median_ns", True), ("median_ns", -1)):
                with self.subTest(runner=binary.name, field=field):
                    path = Path(f"{binary}.rows", "cold", "w01.json")
                    original = path.read_text()
                    self.alter(binary, "cold", "w01", **{field: value})
                    result = self.compare("cold")
                    path.write_text(original)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(self.verdicts(result), {("cold", "w00"): "PASS"})
                    self.assertNotIn("mismatches", result.stdout)

    def test_a_runner_that_crashes_after_printing_a_row_aborts_the_comparison(self):
        Path(f"{self.silk}.rows", "cold", "w01.json.crash").touch()
        result = self.compare("cold")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.verdicts(result), {("cold", "w00"): "PASS"})
        self.assertNotIn("mismatches", result.stdout)

    def test_an_incomplete_workload_set_is_rejected_before_any_run(self):
        (self.workloads / "w44.json").unlink()
        result = self.compare()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("expected 45 workloads, found 44", result.stderr)
        self.assertFalse(Path(f"{self.zig}.log").exists())

    def test_baseline_reports_speedup_and_must_return_the_same_outcome(self):
        baseline = self.runner("base/guillotine-silk-bench", "guillotine-silk", 300)
        result = self.compare(BASELINE=str(baseline))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("warm: median speedup over baseline 3.00x, geomean 3.00x\n", result.stdout)

        self.alter(baseline, "cold", "w05", gas_used=1)
        result = self.compare(BASELINE=str(baseline))
        self.assert_only_mismatch(result, ("cold", "w05"), "baseline_gas_used")


if __name__ == "__main__":
    unittest.main()
