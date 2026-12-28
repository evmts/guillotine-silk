"""Drawing, timing, captions and encoding for the guillotine-silk videos.

Scenes write to a display list (`Canvas`). A frame is rasterised only when its list changes, and
the same list drives the clipping and overlap checks in check.py.
"""

import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SS = 1280, 720, 30, 2
SAFE = (48, 34, 1232, 612)     # scene content
BAND = (0, 624, W, H)          # captions

PAGE, INK, SOFT, FAINT = "#F3F5F8", "#14213A", "#4A5670", "#D5DBE5"
CARD, CODE_BG, CODE_FG = "#FFFFFF", "#14213A", "#EAF0FA"
TEAL, RED, AMBER = "#007A99", "#C4314B", "#B97700"   # Tier 0, Tier 1, highlight

FONT_DIRS = ["/usr/share/fonts/opentype/inter", "/usr/share/fonts/truetype/dejavu"]
FACES = {"regular": "Inter-Regular.otf", "medium": "Inter-Medium.otf", "bold": "Inter-Bold.otf",
         "display": "InterDisplay-Bold.otf", "mono": "DejaVuSansMono.ttf",
         "monob": "DejaVuSansMono-Bold.ttf"}


@lru_cache(None)
def font(face, size):
    for d in FONT_DIRS:
        path = Path(d) / FACES[face]
        if path.exists():
            return ImageFont.truetype(str(path), size)
    raise SystemExit(f"missing font {FACES[face]}; install Inter and DejaVu, or edit FONT_DIRS")


def ease(t, start, dur=0.5):
    x = min(1.0, max(0.0, (t - start) / dur))
    return round(1 - (1 - x) ** 3, 3)


def mix(color, a, on):
    if a >= 1:
        return color
    c, b = (tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for v in (color, on))
    return "#%02X%02X%02X" % tuple(round(q + (p - q) * a) for p, q in zip(c, b))


class Canvas:
    def __init__(self):
        self.ops = []
        self.boxes = []

    def text(self, x, y, s, size=24, face="regular", color=INK, a=1.0, on=PAGE, anchor="ls", maxw=None):
        """One line of text; `y` is the baseline. Fails if it is wider than `maxw`."""
        if a <= 0 or not s:
            return 0
        f = font(face, size)
        l, t, r, b = f.getbbox(s, anchor=anchor)
        width = f.getlength(s)
        if maxw is not None and width > maxw:
            raise ValueError(f"text is {width:.0f}px, limit {maxw}: {s!r}")
        dy = round((1 - a) * 8, 1)
        self.ops.append(("text", x, y + dy, s, size, face, mix(color, a, on), anchor))
        self.boxes.append((x + l, y + t, x + r, y + b, s))
        return width

    def rect(self, x0, y0, x1, y1, fill=CARD, r=10, a=1.0, on=PAGE, outline=None, w=2):
        if a <= 0 or x1 - x0 < 0.5 or y1 - y0 < 0.5:
            return
        self.ops.append(("rect", x0, y0, x1, y1, fill and mix(fill, a, on), r,
                         outline and mix(outline, a, on), w))

    def line(self, pts, color=INK, w=2, a=1.0, on=PAGE):
        if a > 0:
            self.ops.append(("line", tuple(pts), mix(color, a, on), w))

    def arrow(self, p, q, color=SOFT, w=3, a=1.0, on=PAGE, grow=1.0):
        """A straight horizontal or vertical arrow from p to q."""
        if a <= 0 or grow <= 0.02:
            return
        q = (p[0] + (q[0] - p[0]) * grow, p[1] + (q[1] - p[1]) * grow)
        dx, dy = (q[0] > p[0]) - (q[0] < p[0]), (q[1] > p[1]) - (q[1] < p[1])
        self.line([p, (q[0] - dx * 8, q[1] - dy * 8)], color, w, a, on)
        tip = [q, (q[0] - dx * 12 - dy * 7, q[1] - dy * 12 - dx * 7),
               (q[0] - dx * 12 + dy * 7, q[1] - dy * 12 + dx * 7)]
        self.ops.append(("poly", tuple(tip), mix(color, a, on)))

    def code(self, x, y, lines, size=19, lead=29, a=1.0, w=None, title=None, hot=(), pad=18):
        """A code card. `lines` are strings; indices in `hot` get a highlight bar."""
        f = font("mono", size)
        w = w or max(f.getlength(s) for s in lines) + 2 * pad
        top = 30 if title else 0
        h = top + lead * len(lines) + 2 * pad - 8
        self.rect(x, y, x + w, y + h, CODE_BG, 10, a)
        if title:
            self.text(x + pad, y + 30, title, 16, "medium", "#9FB0CC", a, CODE_BG, maxw=w - 2 * pad)
        for i, s in enumerate(lines):
            base = y + pad + top + lead * i + size - 1
            if i in hot:
                mid = base - size * 0.36
                self.rect(x + 6, mid - lead / 2, x + w - 6, mid + lead / 2, "#2C426C", 5, a, CODE_BG)
            self.text(x + pad, base, s, size, "mono", CODE_FG, a, CODE_BG if i not in hot else "#2C426C",
                      maxw=w - 2 * pad)
        return h

    def heading(self, s, t, sub=None):
        self.text(64, 88, s, 40, "display", INK, ease(t, 0, 0.4), maxw=1150)
        if sub:
            self.text(64, 124, sub, 22, "regular", SOFT, ease(t, 0.1, 0.4), maxw=1150)

    def source(self, s):
        self.text(64, 604, s, 17, "regular", SOFT, maxw=1150)


def rasterise(ops):
    im = Image.new("RGB", (W * SS, H * SS), PAGE)
    d = ImageDraw.Draw(im)
    sc = lambda *v: [round(k * SS) for k in v]
    for op in ops:
        if op[0] == "text":
            _, x, y, s, size, face, color, anchor = op
            d.text(sc(x, y), s, color, font(face, size * SS), anchor=anchor)
        elif op[0] == "rect":
            _, x0, y0, x1, y1, fill, r, outline, w = op
            r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
            d.rounded_rectangle(sc(x0, y0, x1, y1), r * SS, fill, outline, w * SS if outline else 0)
        elif op[0] == "line":
            d.line([tuple(sc(*p)) for p in op[1]], op[2], round(op[3] * SS), joint="curve")
        else:
            d.polygon([tuple(sc(*p)) for p in op[1]], op[2])
    return im.reduce(SS)


def wrap(s, size, maxw, face="medium"):
    f, lines, cur = font(face, size), [], ""
    for word in s.split():
        trial = (cur + " " + word).strip()
        if f.getlength(trial) > maxw and cur:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur]


class Scene:
    """`draw(canvas, t, at)` paints second `t`; `at[i]` is when caption `i` starts."""

    def __init__(self, draw, *captions):
        self.draw, self.captions = draw, captions
        self.at, t = [], 0.0
        for s in captions:
            self.at.append(t)
            # 16.5 characters a second plus a beat, on whole frames.
            t += round(max(2.6, len(s) / 16.5 + 0.5) * FPS) / FPS
        self.dur = t


class Video:
    def __init__(self, name, title, scenes):
        self.name, self.title, self.scenes = name, title, scenes
        self.dur = sum(s.dur for s in scenes)
        self.frames = round(self.dur * FPS)

    def cues(self):
        base = 0.0
        for s in self.scenes:
            for i, text in enumerate(s.captions):
                end = s.at[i + 1] if i + 1 < len(s.at) else s.dur
                yield base + s.at[i], base + end, text
            base += s.dur

    def canvas(self, t):
        base = 0.0
        for k, s in enumerate(self.scenes):
            if t < base + s.dur - 1e-6 or k == len(self.scenes) - 1:
                break
            base += s.dur
        c = Canvas()
        local = t - base
        s.draw(c, local, s.at + [s.dur])
        i = max(j for j, a in enumerate(s.at) if local >= a - 1e-6)
        c.rect(*BAND, fill=INK, r=0)
        lines = wrap(s.captions[i], 26, 1130)
        if len(lines) > 2:
            raise ValueError(f"caption needs {len(lines)} lines: {s.captions[i]!r}")
        for n, line in enumerate(lines):
            y = 681 if len(lines) == 1 else 664 + 34 * n
            c.text(W / 2, y, line, 26, "medium", "#FFFFFF", on=INK, anchor="ms", maxw=1130)
        return c

    def vtt(self):
        stamp = lambda s: "%02d:%02d:%06.3f" % (s // 3600, s % 3600 // 60, s % 60)
        rows = [f"WEBVTT - {self.title}", ""]
        for n, (a, b, text) in enumerate(self.cues(), 1):
            rows += [str(n), f"{stamp(a)} --> {stamp(b)}", *wrap(text, 26, 1130), ""]
        return "\n".join(rows)

    def render(self, out, vtt):
        """Encodes H.264 with burned-in captions plus an off-by-default soft subtitle track."""
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(vtt),
               "-map", "0:v", "-map", "1:s", "-c:v", "libx264", "-threads", "1", "-preset", "medium",
               "-crf", "18", "-pix_fmt", "yuv420p", "-c:s", "mov_text", "-disposition:s:0", "0",
               "-metadata:s:s:0", "language=eng", "-metadata", f"title={self.title}",
               "-fflags", "+bitexact", "-flags:v", "+bitexact", "-movflags", "+faststart", str(out)]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        last, raw, drawn = None, b"", 0
        for n in range(self.frames):
            ops = self.canvas(n / FPS).ops
            if ops != last:
                raw, last, drawn = rasterise(ops).tobytes(), ops, drawn + 1
            p.stdin.write(raw)
        p.stdin.close()
        if p.wait():
            raise SystemExit("ffmpeg failed")
        return drawn
