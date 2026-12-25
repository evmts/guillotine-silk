# guillotine-silk videos

Three short silent videos about guillotine-silk at commit `832d05c`, drawn in Python and encoded with ffmpeg.

| Video | Length | Subject |
| --- | --- | --- |
| `state` | 78.9 s | Purpose, test evidence, speed, growth, adoption data, alternatives |
| `product` | 61.8 s | One contract from workload file to checked output |
| `engineering` | 66.8 s | One loop from `benchMain` through Tier 0, promotion and Tier 1 |

Each is 1280x720 at 30 fps with no audio. Captions are burned in, included as a soft track that is
off by default, and saved in `captions/*.vtt` for a later voiceover.

## Rerun

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python render.py all --out out     # a few minutes on one core
.venv/bin/python check.py out                # layout, captions, examples, MP4 streams
.venv/bin/python verify_sources.py out/cache # downloads public sources, rechecks the facts
npm install --ignore-scripts && node crosscheck.mjs   # reruns the examples on EthereumJS
```

To preview one frame, run `render.py product --out out --frame 12.5`. After changing a caption, run
`render.py --captions`.

Built with Python 3.13, Pillow 13.0.0, ffmpeg 6.1.1 (libx264), Node 22.24 and `@ethereumjs/vm` 10.2.0.
The fonts are Inter and DejaVu Sans Mono, installed on the system; `FONT_DIRS` in `lib.py` sets the paths.

## Files

| File | Contents |
| --- | --- |
| `render.py`, `lib.py` | entry point; drawing, timing, captions, encoding |
| `scenes_*.py` | one video each, with its captions |
| `facts.py` | the figures and code excerpts on screen |
| `examples/*.json` | the two workloads, for `guillotine-silk-bench --workload` |
| `crosscheck.mjs`, `data/crosscheck.json` | the examples on an independent EVM, and its saved result |
| `model.py` | a small model of the tier policy, used for the dispatch counts |
| `verify_sources.py`, `check.py` | checks |
| `SOURCES.md` | citations and gaps |

## What was not run

guillotine-silk itself was not built or run. `AGENTS.md` allows builds only through
`scripts/cf_run.sh`, which needs an authenticated `cfbox`. So:

- The output in `product` is expected output. EthereumJS returned the same success, gas and output,
  and the repository's unit test expects the same call gas.
- The dispatch counts for the loop in `engineering` (806, 512, 507) come from `model.py`. The model's
  gas, output and opcode count agree with EthereumJS; its dispatch counts have no independent check.
- Test totals and timings are the project's own reports. Only the averages were recomputed.
