import importlib.util
import json
import pathlib
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).parents[1] / "tools" / "stratum_replay.py"
SPEC = importlib.util.spec_from_file_location("stratum_replay", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class StratumReplayTests(unittest.TestCase):
    def test_correlates_authorize_and_share_acknowledgements(self):
        rows = [
            {"connection": 1, "direction": "client_to_pool", "id": 1, "method": "mining.subscribe"},
            {"connection": 1, "direction": "pool_to_client", "id": 1, "result": True},
            {"connection": 1, "direction": "client_to_pool", "id": 2, "method": "mining.authorize"},
            {"connection": 1, "direction": "pool_to_client", "id": 2, "result": True},
            {"connection": 1, "direction": "pool_to_client", "id": None, "method": "mining.notify",
             "params": {"type": "object", "fields": {"job_id": "job_1", "target": "ffff"}}},
            {"connection": 1, "direction": "client_to_pool", "id": 3, "method": "mining.submit"},
            {"connection": 1, "direction": "pool_to_client", "id": 3, "result": True},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "capture.jsonl"
            path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
            report = MODULE.analyze(path)
        self.assertEqual(report["authorize"]["accepted_acks"], 1)
        self.assertEqual(report["shares"]["submit_requests"], 1)
        self.assertEqual(report["shares"]["accepted_acks"], 1)
        self.assertEqual(report["notify_shapes"][0]["fields"], ["job_id", "target"])
        self.assertEqual(report["unanswered_requests"], [])

    def test_capture_relay_null_error_sentinel_is_accepted(self):
        rows = [
            {"connection": 4, "direction": "client_to_pool", "id": 41, "method": "mining.submit"},
            {"connection": 4, "direction": "pool_to_client", "id": 41,
             "result": True, "error": {"type": "NoneType"}},
            {"connection": 4, "direction": "client_to_pool", "id": 42, "method": "mining.authorize"},
            {"connection": 4, "direction": "pool_to_client", "id": 42,
             "result": True, "error": {"type": "NoneType"}},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "capture.jsonl"
            path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
            report = MODULE.analyze(path)
        self.assertEqual(report["authorize"]["accepted_acks"], 1)
        self.assertEqual(report["authorize"]["rejected_acks"], 0)
        self.assertEqual(report["shares"]["accepted_acks"], 1)
        self.assertEqual(report["shares"]["rejected_acks"], 0)
        self.assertEqual(report["pool_error_codes"], {})

    def test_reports_unanswered_and_rejected_requests(self):
        rows = [
            {"connection": 2, "direction": "client_to_pool", "id": 8, "method": "mining.authorize"},
            {"connection": 2, "direction": "pool_to_client", "id": 8,
             "error": {"code": 20, "message_length": 18}},
            {"connection": 2, "direction": "client_to_pool", "id": 9, "method": "mining.submit"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "capture.jsonl"
            path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
            report = MODULE.analyze(path)
        self.assertEqual(report["authorize"]["rejected_acks"], 1)
        self.assertEqual(report["pool_error_codes"], {"20": 1})
        self.assertEqual(report["unanswered_requests"], [
            {"connection": 2, "id": "9", "method": "mining.submit"}
        ])


if __name__ == "__main__":
    unittest.main()
