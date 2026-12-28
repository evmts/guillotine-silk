"""Run inside cf_run.sh with NEED_BENCH=1 after scripts/build.sh."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from compare import SILK, KEYS, ZIG, run

COUNTERS = """wall_ns total_evm_ops total_dispatches tier0_ops tier1_ops tier_promotions
blocks_compiled compile_ns jumpdest_proofs sload_count sstore_count tload_count
tstore_count keccak_count call_count create_count log_count""".split()
RANKINGS = ("top_opcodes", "top_fusions", "top_trigrams")


def trace(path, profile=False, mode="warm", dest="-", binary=SILK):
    cmd = [binary, "--workload", str(path), "--mode", mode,
           "--trace-profile" if profile else "--trace", str(dest)]
    data = subprocess.check_output(cmd)
    if dest != "-":
        assert not data
        data = dest.read_bytes()
    if profile:
        p = json.loads(data)
        assert p["schema_version"] == 1 and p["mode"] == mode
        assert p["engine"] == "guillotine-silk"
        assert all(type(p[k]) is int and p[k] >= 0 for k in COUNTERS)
        assert p["tier0_ops"] + p["tier1_ops"] == p["total_evm_ops"]
        assert p["wall_ns"] > 0
        for key in RANKINGS:
            assert all(isinstance(s, str) and type(n) is int and n > 0 for s, n in p[key])
            assert p[key] == sorted(p[key], key=lambda pair: -pair[1])
        assert all(re.fullmatch("0x[0-9a-f]{2,3}", k) and type(v) is int and v >= 0
                   for k, v in p["precompile_calls"].items())
        return p
    rows = list(map(json.loads, data.splitlines()))
    last = rows.pop()
    assert last["summary"] is True and last["steps"] == len(rows)
    for i, step in enumerate(rows):
        assert step["step"] == i and step["depth"] >= 1 and step["tier"] == 0
        assert all(type(step[k]) is int and step[k] >= 0
                   for k in ("op", "gas", "gasCost", "pc", "memSize", "refund"))
        assert all(re.fullmatch("0x(0|[1-9a-f][0-9a-f]{0,63})", v) for v in step["stack"])
    return rows, last


def same(a, b):
    assert all(a[k] == b[k] for k in KEYS), (a, b)


def check_steps(path, dest):
    rows, last = trace(path, dest=dest)
    names = [s["opName"] for s in rows]
    triples = Counter(",".join(t) for t in zip(names, names[1:], names[2:]))
    for mode in ("cold", "warm"):
        p = trace(path, True, mode)
        same(p, last)
        assert len(rows) == p["total_evm_ops"]
        for key, hist in [("top_opcodes", Counter(names)), ("top_trigrams", triples)]:
            ranking = p[key]
            assert len({name for name, _ in ranking}) == len(ranking), (key, "duplicate name")
            assert all(hist[name] == n for name, n in ranking), (key, "wrong count")
            # Compare frequencies only so tied names can trade places at the cutoff.
            expected = [n for _, n in hist.most_common(20)]
            assert [n for _, n in ranking] == expected, (key, ranking, expected)
    return rows, last


def main():
    files = [p for p in sorted(Path("/tmp/workloads").glob("[!.]*.json"))
             if "tx" in json.loads(p.read_bytes())]
    assert len(files) == 45
    os.environ.update(SAMPLES="1", WARMUP="0")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "trace"
        path = Path(tmp) / "example.json"
        workload = json.loads(Path("/tmp/workloads/factorial.json").read_bytes())
        workload["name"] = 'quote"\\line\n'
        account = next(a for a in workload["accounts"] if a["code"] != "0x")
        account["code"] = "0x60016002015f525f5160205ff3"
        path.write_text(json.dumps(workload))
        rows, last = check_steps(path, out)
        assert [r["pc"] for r in rows] == [0, 2, 4, 5, 6, 7, 8, 9, 11, 12]
        assert rows[2]["stack"] == ["0x1", "0x2"] and rows[3]["stack"] == ["0x3"]
        assert rows[5]["memSize"] == 32 and rows[0]["gas"] - rows[1]["gas"] == 3
        assert last["workload"] == workload["name"] and last["output_hex"].endswith("03")
        account["code"] = "0x5f01"
        path.write_text(json.dumps(workload))
        rows, last = check_steps(path, "-")
        assert not last["success"] and len(rows) == 2
        for name in ("counter", "deep_call_revert", "factorial", "fibonacci", "loop_arithmetic"):
            path = Path("/tmp/workloads") / (name + ".json")
            rows, last = check_steps(path, out)
            if name == "deep_call_revert":
                assert max(s["depth"] for s in rows) > 1
            if "PEER" in os.environ:
                other, summary = trace(path, binary=os.environ["PEER"])
                same(last, summary)
                assert rows == other, name
            p = trace(path, True)
            print(name, len(rows), p["total_dispatches"], p["top_fusions"][:5], flush=True)
        for path in files:
            for mode in ("cold", "warm"):
                p = trace(path, True, mode, out)
                same(p, run(ZIG, "guillotine", path, mode))
                if path.stem == "factorial" and mode == "cold":
                    assert p["tier0_ops"] and p["tier1_ops"] and p["compile_ns"]
                    assert p["blocks_compiled"] and p["jumpdest_proofs"]
                if path.stem == "precompile_sha256":
                    assert p["precompile_calls"]["0x02"] >= 1
    print("90 profiles matched Zig, step traces and opcode histograms verified")


if __name__ == "__main__":
    main()
