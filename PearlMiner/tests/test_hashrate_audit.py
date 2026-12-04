import importlib.util
import pathlib
import unittest

SCRIPT = pathlib.Path(__file__).parents[1] / "tools" / "hashrate_audit.py"
SPEC = importlib.util.spec_from_file_location("hashrate_audit", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class HashrateAuditTests(unittest.TestCase):
    def test_pool_local_ratio(self):
        result = MODULE.analyze(160.68, 135.92, 203, 1, 0)
        self.assertEqual(result["pool_to_local_percent"], 84.59)
        self.assertEqual(result["shares"]["accepted"], 203)
        self.assertEqual(result["shares"]["rejected_percent"], 0.0)

    def test_invalid_local_rate(self):
        with self.assertRaises(ValueError):
            MODULE.analyze(0, 100, 1, 0, 0)


if __name__ == "__main__":
    unittest.main()
