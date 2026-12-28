"""Exercise the trace ranking gate with local fixtures, without an EVM runner."""

from collections import Counter
import unittest
from unittest.mock import patch

import check_trace


def check(names, **overrides):
    rows = [{"opName": name} for name in names]
    summary = dict(workload="fixture", success=True, gas_used=123, output_hex="0x")
    triples = [",".join(group) for group in zip(names, names[1:], names[2:])]
    profile = dict(summary, total_evm_ops=len(rows),
                   top_opcodes=Counter(names).most_common(20),
                   top_trigrams=Counter(triples).most_common(20))
    profile.update(overrides)
    with patch.object(check_trace, "trace", side_effect=[(rows, summary), profile, profile]):
        check_trace.check_steps("fixture", "-")


class TraceRankings(unittest.TestCase):
    def test_duplicate_names(self):
        with self.assertRaises(AssertionError):
            check(["ADD", "STOP"], top_opcodes=[("ADD", 1)] * 2)
        with self.assertRaises(AssertionError):
            check(["ADD", "ADD", "ADD", "STOP"], top_trigrams=[("ADD,ADD,ADD", 1)] * 2)

    def test_omitted_higher_count(self):
        others = [f"PUSH{i}" for i in range(1, 21)]
        with self.assertRaises(AssertionError):
            check(["ADD", "ADD"] + others, top_opcodes=[(name, 1) for name in others])

    def test_ties_allow_any_order_and_choice_at_cutoff(self):
        names = [f"PUSH{i}" for i in range(1, 22)]
        check(names, top_opcodes=[(name, 1) for name in reversed(names[1:])])


if __name__ == "__main__":
    unittest.main()
