"""Rechecks on-screen facts against public sources.

  python3 verify_sources.py DIR     DIR is a cache; missing files are downloaded there, anonymously

Checks the commit of each archive, the code excerpts line by line, the speed averages from the
raw timing tables, code size and test counts at three commits, and the README claims.
"""

import datetime
import json
import math
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

from facts import (EXCERPTS, FAMILY, GROWTH, NEGATIVE_CONTROL, NPM_MONTHLY, OBSERVED, PROFILES, SHA,
                   SPEED_VS_ZIG)
from model import HERE, code_of

RAW = "https://raw.githubusercontent.com"
ARCHIVE = "https://codeload.github.com/evmts/guillotine-silk/tar.gz"


def get(cache, name, url):
    path = cache / name
    if not path.exists():
        with urllib.request.urlopen(url, timeout=60) as r:
            path.write_bytes(r.read())
    return path


def archive(cache, sha):
    """The files of one commit, checked against the commit ID git stores in the archive."""
    with tarfile.open(get(cache, f"silk-{sha}.tgz", f"{ARCHIVE}/{sha}")) as t:
        assert t.pax_headers["comment"] == sha
        members = [m for m in t.getmembers() if m.isfile()]
        stamp = datetime.datetime.fromtimestamp(max(m.mtime for m in members), datetime.UTC)
        return {m.name.split("/", 1)[1]: t.extractfile(m).read().decode() for m in members}, stamp


def main():
    cache = Path(sys.argv[1])
    cache.mkdir(parents=True, exist_ok=True)
    files, _ = archive(cache, SHA)
    readme, bench = files["README.md"], files["BENCHMARKS.md"]

    for key, (path, first, lines) in EXCERPTS.items():
        source = files[path].split("\n")[first - 1:first - 1 + len(lines)]
        indent = len(source[0]) - len(source[0].lstrip())
        assert [s[indent:] for s in source] == lines, key
    print(f"excerpts: {len(EXCERPTS)} match")

    for run in "AB":
        block = bench.split(f"<summary>Run {run} ")[1].split("</details>")[0]
        rows = [[int(x.replace(",", "")) for x in m.group(1).split("|")]
                for m in re.finditer(r"^\| `\w+` \| (.+) \|$", block, re.M)]
        assert len(rows) == 45
        for mode, zig, silk in (("cold", 0, 1), ("warm", 3, 4)):
            mean = math.exp(sum(math.log(r[zig] / r[silk]) for r in rows) / 45)
            assert abs(mean - SPEED_VS_ZIG[run, mode]) < 0.00051, (run, mode, mean)
            assert f"| {run} {mode} | {SPEED_VS_ZIG[run, mode]:.3f}×" in readme
        name = next(r for r in re.findall(r"^\| `loop_arithmetic` \| (.+) \|$", block, re.M))
        v = [int(x.replace(",", "")) for x in name.split("|")]
        assert v[0] < v[1] and v[3] < v[4]
    print("speed: four averages recomputed from 180 timing pairs")

    for sha, date, lines, tests in GROWTH:
        old, stamp = archive(cache, sha)
        assert stamp.strftime("%Y-%m-%d %H:%M") == date, stamp
        got = sum(s.count("\n") for n, s in old.items() if n.startswith("src/") and n.endswith(".silk"))
        assert got == lines, got
        assert f"{tests} / {tests} |" in old["README.md"]
    assert files["src/tests.silk"].count('\ntest "') == 24
    print("growth: dates, lines and test counts match at three commits")

    assert f"fails {NEGATIVE_CONTROL:,} cases" in readme.replace("\n", " ")
    for name, ops, dispatches in PROFILES:
        assert f"| {name} | {ops:,} | {dispatches:,} |" in bench
    tests = files["src/tests.silk"]
    assert "1000000 - 22224" in tests
    for name, start in (("storage", "0x60, 0x2a, 0x60, 1, 0x55"), ("loop", "0x60, 0, 0x5b, 0x60, 1")):
        body = next(m for m in re.findall(r"\]u8 = \{(.+?)\}", tests) if m.startswith(start))
        assert bytes(int(x, 0) for x in body.split(",")) == code_of(name), name
    print("examples: bytecode equals the project's unit tests")

    for lang, (repo, sha) in FAMILY.items():
        text = get(cache, f"readme-{lang}.md", f"{RAW}/{repo}/{sha}/README.md").read_text()
        assert re.search(r"66,652\s?/\s?66,652", text), lang
    print(f"family: {len(FAMILY)} READMEs state 66,652 / 66,652")

    snap = json.loads((HERE / "data" / "npm.json").read_text())
    assert snap["observed"] == OBSERVED and [tuple(x) for x in snap["monthly"]] == NPM_MONTHLY
    print("npm: figures equal the saved snapshot (live counts change daily)")


if __name__ == "__main__":
    main()
