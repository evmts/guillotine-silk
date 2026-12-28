"""Exercise the EEST wrapper with a local stand-in for its single Bash command."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class Wrapper(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "scripts").mkdir()
        (self.root / "build").mkdir()
        shutil.copyfile(Path(__file__).with_name("eest.sh"), self.root / "scripts/eest.sh")
        for path, script in {
            "scripts/build.sh": "#!/bin/bash\nexit 0\n",
            "scripts/cf_run.sh": r"""#!/bin/bash
set -euo pipefail
[[ $# == 1 && $NEED_EEST == 1 ]]
cmd=${1//\/tmp\/eest-/build\/eest-}
eval "$cmd"
""",
            "build/guillotine-silk-eest": """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
print(json.dumps(args))
sys.exit(int(args[args.index('--tier') + 1] == os.getenv('FAIL_TIER')))
""",
        }.items():
            target = self.root / path
            target.write_text(script)
            target.chmod(0o755)

    def wrapper(self, *args, code=0, **env):
        p = subprocess.run(["bash", "scripts/eest.sh", *args], cwd=self.root,
                           env={"PATH": os.environ["PATH"], **env},
                           capture_output=True, text=True, timeout=10)
        self.assertEqual(p.returncode, code, (p.stdout, p.stderr))
        return [json.loads(line) for line in p.stdout.splitlines() if line.startswith("[")]

    def test_full_run_counts_every_tier_and_keeps_failure(self):
        for rows in (self.wrapper(), self.wrapper(FAIL_TIER="0", code=1),
                     self.wrapper("--filter", "")):
            self.assertEqual(len(rows), 3)
            for tier, args in zip(("adaptive", "0", "1"), rows):
                self.assertEqual(args, ["--dir", "/tmp/eest/fixtures/state_tests", "--tier", tier,
                                        "--threads", "4", "--expected-cases", "66652"])

    def test_filtered(self):
        text = "alpha test * [x] 'quoted'"
        rows = self.wrapper("--threads", "2", "--filter", text, TIERS="1")
        self.assertEqual(rows, [["--dir", "/tmp/eest/fixtures/state_tests", "--tier", "1",
                                 "--threads", "2", "--filter", text]])

    def test_rejects_incomplete_and_conflicting_arguments(self):
        for args in (("--filter",), ("--tier", "1"), ("--dir", "."), ("--expected-cases", "1")):
            self.assertEqual(self.wrapper(*args, code=2), [])


if __name__ == "__main__":
    unittest.main()
