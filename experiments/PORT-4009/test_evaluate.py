"""Check that incomplete or incorrect flight reports cannot pass evaluation."""
import contextlib
import io
import json
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

here = Path(__file__).parent
mutants = {"divisor_shift": 143, "dup_dup_order": 140, "mask_wide": 126,
           "pair_rotate": 145, "sar_fill_lost": 136, "slot_sub_adds": 146, "swap_pop_gas": 115}


def evaluate(root, problem):
    def invoke(argv, **kwargs):
        binary = Path(argv[0]).name
        answer = {"verdict": "same"}
        if binary.startswith("flight-"):
            name = binary[7:]
            answer.update(verdict="diverged", why="gas", handler=mutants[name], pc=2, block_pc=0)
            if name == "swap_pop_gas":
                if problem in ("unlocated", "same"):
                    answer = {"verdict": problem}
                if problem == "truncated":
                    answer = {"verdict": "diverged", "why": "gas"}
            if problem == "mutant" and name == "mask_wide":
                answer["handler"] = 115
        elif "--fault-nth" in argv:
            if argv[argv.index("--fault-nth") + 1] == "0":
                answer.update(fault_hits=1)
            else:
                answer.update(verdict="diverged", handler=116, pc=0, block_pc=0, why="stack",
                              outcome="differs", depth=1, start=1, event=2, truth_depth=1,
                              truth_pc=1 if problem == "offset" else 0, truth_event=1)
                if problem == "missed":
                    answer = {"verdict": "unlocated", "truth_pc": 0}
        status = {"same": 0, "diverged": 3, "unlocated": 4}[answer["verdict"]]
        return subprocess.CompletedProcess(argv, status, json.dumps(answer), "")

    args = [str(here / "evaluate.py"), str(root), str(root), str(root / "empty"), "1"]
    with patch.object(sys, "argv", args), patch.object(subprocess, "run", invoke), contextlib.redirect_stdout(io.StringIO()):
        try:
            runpy.run_path(args[0], run_name="__main__")
        except SystemExit as error:
            return error.code
    raise AssertionError("evaluator returned without a result")


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "sample.json").write_text('{"accounts":[{"code":"0x5b9050"}]}')
    for name in mutants:
        (root / f"flight-{name}").touch()
    for problem in ("none", "offset", "missed", "unlocated", "truncated", "same", "mutant", "missing"):
        if problem == "missing":
            (root / "flight-mask_wide").unlink()
        expected = int(problem != "none")
        actual = evaluate(root, problem)
        if actual != expected:
            raise AssertionError((problem, actual, expected))
print("8 evaluator controls passed")
