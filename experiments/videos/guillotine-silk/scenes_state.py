"""Video 1: where the project stands."""

from facts import GROWTH, NEGATIVE_CONTROL, NPM_MONTHLY, SPEED_VS_ZIG
from lib import CARD, FAINT, INK, PAGE, RED, SOFT, TEAL, Scene, Video, ease


def title(c, t, at):
    c.text(64, 230, "guillotine-silk", 92, "display", INK, ease(t, 0))
    c.text(68, 290, "An Ethereum Virtual Machine written in Silk", 32, "medium", SOFT, ease(t, 0.3))
    a = ease(t, at[1])
    c.rect(64, 372, 72, 494, RED, 3, a)
    c.text(100, 404, "“Its primary purpose is to serve as a cross-language testbed", 30, "medium", INK, a)
    c.text(100, 446, "for improving the official Zig Guillotine EVM.”", 30, "medium", INK, a)
    c.text(100, 488, "README.md", 20, "regular", SOFT, a)
    c.source("State of the project at commit 832d05c, 25 December 2026")


def family(c, t, at):
    c.heading("One design, five languages", t)
    a = ease(t, 0.3)
    c.rect(64, 230, 384, 420, INK, 14, a)
    c.text(224, 316, "Zig Guillotine", 34, "bold", "#FFFFFF", a, INK, "ms")
    c.text(224, 356, "the official engine", 22, "regular", "#C9D4E8", a, INK, "ms")
    for i, name in enumerate(["C", "Swift", "Go", "Silk"]):
        b = ease(t, 0.7 + 0.25 * i)
        y = 150 + 108 * i
        hot = name == "Silk"
        c.rect(560, y, 1216, y + 88, CARD, 12, b, outline=RED if hot else FAINT, w=3 if hot else 2)
        c.text(590, y + 55, name, 32, "bold", INK, b, CARD)
        c.arrow((548, y + 44), (468, y + 44), RED if hot else SOFT, 3, b)
        d = ease(t, at[1] + 0.2 * i)
        c.text(1190, y + 55, "66,652 / 66,652", 30, "medium", INK, d, CARD, "rs")
    b = ease(t, 1.6)
    c.line([(466, 194), (466, 518)], SOFT, 3, b)
    c.arrow((466, 325), (392, 325), SOFT, 3, b)
    c.text(224, 462, "Lessons from each port", 21, "medium", SOFT, b, anchor="ms")
    c.text(224, 492, "feed the Zig engine", 21, "medium", SOFT, b, anchor="ms")
    c.text(224, 398, "66,652 / 66,652", 24, "medium", "#FFFFFF", ease(t, at[1]), INK, "ms")
    c.source("Sources: the five README files, read 25 Dec 2026. Scores are project-reported.")


def evidence(c, t, at):
    c.heading("The test claim comes with a control", t, "Ethereum state tests, EEST v21.0.3, Frontier to Osaka")
    for i, name in enumerate(["Adaptive", "Tier 0 only", "Tier 1 only"]):
        y = 186 + 74 * i
        g = ease(t, 0.3 + 0.3 * i, 0.8)
        c.text(64, y + 32, name, 26, "medium", INK)
        c.rect(260, y, 260 + 700 * g, y + 44, TEAL, 5)
        c.text(984, y + 32, "66,652 pass", 26, "bold", INK, g)
    a = ease(t, at[1])
    c.line([(64, 424), (1216, 424)], FAINT, 2, a)
    c.text(64, 474, "Control", 26, "medium", INK, a)
    c.text(260, 520, "Same suite with warm SLOAD charged 101 gas instead of 100", 20, "regular", SOFT, a)
    g = ease(t, at[1] + 0.3, 0.8)
    c.rect(260, 444, 260 + 700 * g, 488, FAINT, 5, a)
    c.rect(260, 444, 260 + 700 * NEGATIVE_CONTROL / 66652 * g, 488, RED, 5, a)
    c.text(984, 476, "1,619 fail", 26, "bold", INK, g)
    c.source("Source: README.md, Verification. Project-reported, not rerun for this video.")


def speed(c, t, at):
    c.heading("Speed is close to the Zig reference", t, "Zig time divided by Silk time, geometric mean of 45 workloads. Higher favours Silk.")
    x0, x1, lo, hi = 300, 1080, 0.8, 1.1
    sx = lambda v: x0 + (x1 - x0) * (v - lo) / (hi - lo)
    for v in (0.8, 0.9, 1.0, 1.1):
        c.line([(sx(v), 186), (sx(v), 524)], INK if v == 1 else FAINT, 3 if v == 1 else 2)
        c.text(sx(v), 554, f"{v:.1f}×", 20, "medium", SOFT, anchor="ms")
    c.text(sx(1) - 14, 174, "Zig faster", 20, "medium", SOFT, anchor="rs")
    c.text(sx(1) + 14, 174, "Silk faster", 20, "medium", SOFT)
    for i, ((run, mode), v) in enumerate(SPEED_VS_ZIG.items()):
        y = 222 + 80 * i
        g = ease(t, 0.5 + 0.25 * i, 0.7)
        x = sx(1 + (v - 1) * g)
        color = TEAL if mode == "cold" else RED
        c.text(64, y + 9, f"Run {run}, {mode}", 26, "medium", INK)
        c.line([(sx(1), y), (x, y)], color, 6)
        c.rect(x - 11, y - 11, x + 11, y + 11, color, 11, outline=PAGE, w=2)
        c.text(x + (20 if v > 1 else -20), y + 9, f"{v:.3f}×", 24, "bold", INK, g, anchor="ls" if v > 1 else "rs")
    c.source("Source: BENCHMARKS.md, both timing tables. Shared cloud CPUs; axis starts at 0.8.")


def growth(c, t, at):
    c.heading("Growth so far is code and tests", t, "Lines of Silk in src/ at three commits")
    for i, (sha, date, lines, tests) in enumerate(GROWTH):
        x = 150 + 360 * i
        g = ease(t, 0.3 + 0.35 * i, 0.8)
        h = 280 * lines / 6567 * g
        c.rect(x, 500 - h, x + 150, 500, TEAL, 5)
        c.text(x + 75, 486 - h, f"{lines:,}", 30, "bold", INK, g, anchor="ms")
        c.text(x + 75, 534, date[8:10].lstrip("0") + " Dec, " + date[11:], 22, "medium", INK, anchor="ms")
        c.text(x + 75, 562, sha[:7], 18, "mono", SOFT, anchor="ms")
        b = ease(t, at[1] + 0.2 * i)
        c.text(x + 172, 440, str(tests), 40, "bold", RED, b)
        c.text(x + 172, 468, "unit tests", 20, "medium", SOFT, b)
    c.line([(110, 500), (1170, 500)], INK, 2)
    c.source("Source: commit archives and the README at each commit. Times are UTC.")


def adoption(c, t, at):
    c.heading("Adoption data is thin", t)
    c.text(64, 168, "npm downloads, last month", 22, "medium", SOFT, ease(t, 0.2))
    rows = [("guillotine-silk", "not published", 0.3)] + [
        (n, f"{v:,}", at[1] + 0.3 * i) for i, (n, v) in enumerate(reversed(NPM_MONTHLY))]
    for i, (name, value, start) in enumerate(rows):
        a, y = ease(t, start), 192 + 92 * i
        c.rect(64, y, 684, y + 76, CARD, 10, a, outline=RED if i == 0 else FAINT)
        c.text(88, y + 47, name, 23, "mono", INK, a, CARD)
        c.text(660, y + 48, value, 27, "bold", INK, a, CARD, "rs")
    a = ease(t, at[2])
    c.text(748, 168, "Unavailable for this video", 22, "medium", SOFT, a)
    for i, s in enumerate(["GitHub stars and forks", "Issues and pull requests", "Clone and visitor counts", "Named production users"]):
        b, y = ease(t, at[2] + 0.2 * i), 192 + 92 * i
        c.rect(748, y, 1216, y + 76, None, 10, b, outline=FAINT)
        c.text(772, y + 47, s, 23, "medium", INK, b)
        c.text(1192, y + 47, "n/a", 23, "medium", SOFT, b, anchor="rs")
    c.source("Source: registry.npmjs.org, 25 Dec 2026. The three packages listed are other projects.")


def workflow(c, t, at):
    c.heading("The workflow is built for maintainers", t)
    for i, (s, d) in enumerate([("check.sh", "types, unit tests, build"), ("eest.sh", "66,652 state tests, 3 modes"), ("bench.sh", "45 workloads against Zig")]):
        a, y = ease(t, 0.2 + 0.2 * i), 176 + 122 * i
        c.rect(64, y, 444, y + 98, CARD, 12, a, outline=FAINT)
        c.text(88, y + 43, s, 26, "monob", INK, a, CARD)
        c.text(88, y + 76, d, 20, "regular", SOFT, a, CARD)
        c.arrow((456, y + 49), (548, y + 49), SOFT, 3, a)
    a = ease(t, 0.8)
    c.rect(560, 176, 856, 518, INK, 14, a)
    c.text(708, 316, "cf_run.sh", 30, "monob", "#FFFFFF", a, INK, "ms")
    c.text(708, 358, "needs a cfbox login", 22, "medium", "#F2C879", ease(t, at[1]), INK, "ms")
    c.arrow((868, 347), (936, 347), SOFT, 3, a)
    c.rect(948, 176, 1216, 518, CARD, 14, a, outline=TEAL, w=3)
    for i, s in enumerate(["Cloudflare", "container", "4 vCPU", "Linux x86-64"]):
        c.text(1082, 294 + 42 * i, s, 27 if i < 2 else 22, "bold" if i < 2 else "regular", INK if i < 2 else SOFT, a, CARD, "ms")
    c.source("Source: README.md, scripts/cf_run.sh")


def rivals(c, t, at):
    c.heading("The alternatives are easier to embed", t)
    rows = [("Revm", "Rust", "README lists Reth, Foundry, Hardhat, Optimism", 0.3),
            ("evmone", "C++", "Loads into an application as an EVMC module", at[1]),
            ("Guillotine", "Zig", "Zig package, C ABI, EVMC, TypeScript SDK", at[1] + 0.8),
            ("guillotine-silk", "Silk", "Two command-line runners: tests, benchmarks", at[2])]
    for i, (name, lang, use, start) in enumerate(rows):
        a, y = ease(t, start), 144 + 108 * i
        last = i == 3
        c.rect(64, y, 1216, y + 90, CARD, 12, a, outline=RED if last else FAINT, w=3 if last else 2)
        c.text(92, y + 56, name, 30, "bold", INK, a, CARD)
        c.text(376, y + 56, lang, 25, "medium", SOFT, a, CARD)
        c.text(500, y + 56, use, 26, "regular", INK, a, CARD, maxw=690)
    c.source("Sources: each project's README, read 25 Dec 2026")


VIDEO = Video("state", "guillotine-silk: state of the project", [
    Scene(title,
          "guillotine-silk is an Ethereum Virtual Machine written in Silk, a systems language.",
          "The README is plain about its purpose: a testbed for the official Zig engine."),
    Scene(family,
          "We read five Guillotine implementations: Zig, C, Swift, Go and Silk.",
          "Each reports the same score: all 66,652 Ethereum state tests pass."),
    Scene(evidence,
          "The Silk port reports that pass in all three execution modes.",
          "As a control, one wrong gas unit makes 1,619 cases fail."),
    Scene(speed,
          "We recomputed the averages against Zig from the published timings.",
          "Cold results edge ahead. Warm results trail, by 1 to 13 percent."),
    Scene(growth,
          "In about 19 days the source grew from 5,172 to 6,567 lines.",
          "Unit tests rose from 17 to 24."),
    Scene(adoption,
          "Adoption is another matter. The Silk port has no npm package.",
          "The Zig engine's package had 560 downloads last month. EthereumJS had 247,921.",
          "Stars, forks and issues were not readable here, so we give no numbers."),
    Scene(workflow,
          "Every build and test runs in a Cloudflare container.",
          "That needs a cfbox login, so forking is open but rerunning is harder."),
    Scene(rivals,
          "Revm's README names clients and developer tools that already use it.",
          "evmone and Zig Guillotine offer embedding interfaces.",
          "guillotine-silk offers two runners, and lessons for the Zig engine."),
])
