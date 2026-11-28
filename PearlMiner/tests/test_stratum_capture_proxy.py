import importlib.util
import pathlib
import unittest

SCRIPT = pathlib.Path(__file__).parents[1] / "tools" / "stratum_capture_proxy.py"
SPEC = importlib.util.spec_from_file_location("stratum_capture_proxy", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class StratumCaptureTests(unittest.TestCase):
    def test_authorize_redacts_account_and_password(self):
        event = MODULE.summarize_message(
            b'{"id":1,"method":"mining.authorize","params":{"wallet":"account123","worker":"rig1","pass":"secret"}}'
        )
        self.assertEqual(event["method"], "mining.authorize")
        fields = event["params"]["fields"]
        self.assertTrue(fields["wallet"]["redacted"])
        self.assertTrue(fields["worker"]["redacted"])
        self.assertTrue(fields["pass"]["redacted"])

    def test_submit_redacts_proof_and_preserves_job_id(self):
        event = MODULE.summarize_message(
            b'{"id":7,"method":"mining.submit","params":{"job_id":"abc_123","plain_proof":"AAAA"}}'
        )
        self.assertEqual(event["params"]["fields"]["job_id"], "abc_123")
        self.assertTrue(event["params"]["fields"]["plain_proof"]["redacted"])

    def test_notify_preserves_field_names_and_types_not_large_payloads(self):
        event = MODULE.summarize_message(
            b'{"id":null,"method":"mining.notify","params":{"job_id":"abc_1","target":"ffff","header":"deadbeef","seed":"abcd"}}'
        )
        fields = event["params"]["fields"]
        self.assertEqual(fields["job_id"], "abc_1")
        self.assertEqual(fields["target"], "ffff")
        self.assertEqual(fields["header"]["type"], "string")
        self.assertEqual(fields["seed"]["type"], "string")

    def test_non_json_is_only_counted(self):
        event = MODULE.summarize_message(b"not-json\n")
        self.assertEqual(event, {"kind": "non_json", "bytes": 8})


if __name__ == "__main__":
    unittest.main()
