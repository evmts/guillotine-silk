"""Exercise the comparison logic without loading native code or starting runners."""
import unittest
from unittest.mock import Mock

from check_precompiles import AMPLE, compare_case


class Expectations(unittest.TestCase):
    def test_shared_failure(self):
        for want, count in ((True, 1), (False, 0), (b"", 1)):
            faults = []
            failure = (False, AMPLE, b"")
            peer = Mock()
            peer.call.return_value = failure
            rows = list(compare_case("OSAKA", "ripemd160", 3, b"", want, peer, faults,
                                     native=Mock(return_value=failure)))
            self.assertEqual(rows, [(AMPLE, failure, failure)])
            self.assertEqual(len(faults), count)

    def test_success_still_probes_fee_and_output(self):
        def result(fork, ident, data, gas):
            return (True, 600, b"result") if gas >= 600 else (False, gas, b"")

        for want, count in ((True, 0), (False, 1), (b"result", 0), (b"other", 1)):
            faults = []
            peer = Mock()
            peer.call.side_effect = result
            rows = list(compare_case("OSAKA", "ripemd160", 3, b"", want, peer, faults, native=result))
            self.assertEqual([gas for gas, _, _ in rows], [AMPLE, 600, 599])
            self.assertEqual(len(faults), count)


if __name__ == "__main__":
    unittest.main()
