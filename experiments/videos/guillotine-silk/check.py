"""Checks the scenes, captions and rendered files. Usage: python3 check.py [MP4 directory]"""

import json
import re
import subprocess
import sys
from pathlib import Path

import model
from lib import BAND, FPS, H, SAFE, W
from render import HERE, VIDEOS


def layout(v):
    """Every half second: text stays in its area, and no two pieces of text overlap."""
    problems = set()
    for n in range(0, v.frames, FPS // 2):
        boxes = v.canvas(n / FPS).boxes
        for x0, y0, x1, y1, s in boxes:
            area = BAND if y0 > SAFE[3] else SAFE
            if x0 < max(area[0], 40) or x1 > min(area[2], W - 40) or y0 < area[1] or y1 > min(area[3], H - 8):
                problems.add(f"{v.name} {n / FPS:.1f}s outside safe area: {s!r}")
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                if min(a[2], b[2]) - max(a[0], b[0]) > 1 and min(a[3], b[3]) - max(a[1], b[1]) > 1:
                    problems.add(f"{v.name} {n / FPS:.1f}s overlap: {a[4]!r} / {b[4]!r}")
    return problems


def seconds(stamp):
    h, m, s = stamp.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def captions(v):
    text = (HERE / "captions" / f"{v.name}.vtt").read_text(encoding="utf-8")
    assert text == v.vtt(), f"{v.name}: sidecar is stale; run render.py --captions"
    spans = [(seconds(a), seconds(b)) for a, b in re.findall(r"^(\S+) --> (\S+)$", text, re.M)]
    assert spans[0][0] == 0 and abs(spans[-1][1] - v.dur) < 0.002
    assert all(abs(x[1] - y[0]) < 0.002 for x, y in zip(spans, spans[1:])), "gap between cues"
    rate = max(len(s) / (b - a) for a, b, s in v.cues())
    assert rate <= 17, f"{v.name}: {rate:.1f} characters per second"
    return len(spans), rate


def movie(v, path):
    probe = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", str(path)]))
    kinds = [s["codec_type"] for s in probe["streams"]]
    assert "audio" not in kinds and kinds.count("video") == 1 and kinds.count("subtitle") == 1, kinds
    s = probe["streams"][kinds.index("video")]
    assert (s["width"], s["height"], s["r_frame_rate"], s["pix_fmt"]) == (W, H, f"{FPS}/1", "yuv420p")
    assert int(s["nb_read_frames"]) == v.frames
    dur = float(probe["format"]["duration"])
    assert abs(dur - v.dur) < 0.1 and 45 <= dur <= 90, dur
    return dur


def examples():
    """The model must agree with the independent EVM on gas, output and opcode count."""
    ref = json.loads((HERE / "data" / "crosscheck.json").read_text())
    code = model.code_of("loop")
    for mode in ("tier0", "adaptive", "tier1"):
        r = model.run(code, mode)
        got = (r["gas"] + 21000, r["out"], r["opcodes"])
        assert got == (ref["loop"]["gas_used"], int(ref["loop"]["output_hex"], 16), ref["loop"]["opcodes"]), got
    for v, s in zip(model.run(code)["visits"], [x for x in ref["loop"]["first_steps"] if x["pc"] == 2]):
        assert (v["gas"], v["stack"]) == (s["gas"], s["stack"])
    assert model.is_jumpdest(code, 2) == (True, 2)
    assert not model.is_jumpdest(bytes([0x60, 4, 0x56, 0x60, 0x5B, 0]), 4)[0]
    st, low = ref["storage"], ref["storage_low_gas"]
    assert (st["success"], st["gas_used"], int(st["output_hex"], 16)) == (True, 43224, 42)
    assert (low["success"], low["gas_used"], low["output_hex"]) == (False, 43000, "0x")
    assert 21000 + 22100 + 18 + 100 + 3 + 3 == 43224


def main():
    examples()
    print("examples: model and EthereumJS agree")
    problems = set()
    for v in VIDEOS.values():
        problems |= layout(v)
        n, rate = captions(v)
        print(f"{v.name}: {v.dur:.2f}s, {n} cues, no caption gaps, peak {rate:.1f} characters/s")
    print("\n".join(sorted(problems)) or "layout: no clipping or overlapping text")
    if len(sys.argv) > 1:
        for v in VIDEOS.values():
            d = movie(v, Path(sys.argv[1]) / f"guillotine-silk-{v.name}.mp4")
            print(f"{v.name}.mp4: {d:.3f}s, {W}x{H}, {FPS} fps, {v.frames} frames, no audio, soft captions")
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
