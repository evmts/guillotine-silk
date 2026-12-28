"""Render entry point.

  python3 render.py all --out OUT            render every video (H.264, no audio)
  python3 render.py state --out OUT          render one
  python3 render.py product --out OUT --frame 12.5    write one PNG
  python3 render.py --captions               rewrite captions/*.vtt only
"""

import argparse
from pathlib import Path

import scenes_engineering
import scenes_product
import scenes_state
from lib import rasterise

HERE = Path(__file__).resolve().parent
VIDEOS = {m.VIDEO.name: m.VIDEO for m in (scenes_state, scenes_product, scenes_engineering)}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", nargs="?", default="all", choices=["all", *VIDEOS])
    p.add_argument("--out", type=Path, default=HERE / "out")
    p.add_argument("--frame", type=float, action="append", help="write a PNG at this second")
    p.add_argument("--captions", action="store_true")
    args = p.parse_args()
    for v in VIDEOS.values() if args.video == "all" else [VIDEOS[args.video]]:
        vtt = HERE / "captions" / f"{v.name}.vtt"
        vtt.write_text(v.vtt(), encoding="utf-8")
        if args.captions:
            print(f"{v.name}: {v.dur:.2f}s, {len(list(v.cues()))} cues")
            continue
        args.out.mkdir(parents=True, exist_ok=True)
        if args.frame:
            for t in args.frame:
                rasterise(v.canvas(t).ops).save(args.out / f"{v.name}-{t:05.1f}.png")
            continue
        out = args.out / f"guillotine-silk-{v.name}.mp4"
        drawn = v.render(out, vtt)
        print(f"{out}: {v.dur:.2f}s, {v.frames} frames, {drawn} drawn")


if __name__ == "__main__":
    main()
