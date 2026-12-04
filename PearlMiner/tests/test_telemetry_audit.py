import importlib.util
import json
import pathlib
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).parents[1] / "tools" / "telemetry_audit.py"
SPEC = importlib.util.spec_from_file_location("telemetry_audit", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TelemetryAuditTests(unittest.TestCase):
    def test_counts_share_results_without_fake_rate_conversion(self):
        rows = [
            {"event": "sample", "local_rate_th_s": 160, "pool_rate_th_s": 136, "pool_window_s": 900},
            {"event": "share_result", "result": "accepted", "share_difficulty": 1000},
            {"event": "share_result", "result": "stale", "share_difficulty": 500},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "telemetry.jsonl"
            path.write_text("\n".join(json.dumps(x) for x in rows), encoding="utf-8")
            result = MODULE.audit(path)
        self.assertEqual(result["share_results"]["accepted"], 1)
        self.assertEqual(result["share_difficulty_sum_raw"]["accepted"], 1000)
        self.assertEqual(result["latest_sample"]["pool_rate_th_s"], 136)
        self.assertIn("No TH/s conversion", result["warning"])

    def test_invalid_json_reports_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "bad.jsonl"
            path.write_text("{bad json}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line 1"):
                MODULE.audit(path)


if __name__ == "__main__":
    unittest.main()
