import base64
import gzip
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import f2pool_adapter as adapter


class F2PoolAdapterTests(unittest.TestCase):
    def setUp(self):
        self.config = adapter.AdapterConfig()

    def test_authorize_translates_wallet_worker_and_metadata(self):
        result = adapter.build_f2pool_authorize(
            {"wallet": "account", "worker": "rig4070ti", "pass": "x"},
            self.config,
            request_id=1,
        )
        self.assertEqual(result["method"], "mining.authorize")
        self.assertEqual(result["params"]["wallet"], "account")
        self.assertEqual(result["params"]["worker"], "rig4070ti")
        self.assertEqual(result["params"]["agent"], "PearlMiner/0.1.0")
        self.assertEqual(result["params"]["devices"], [0])
        self.assertEqual(result["params"]["encoding"], ["plain", "gzip"])
        self.assertEqual(result["params"]["type"], "gpu")

    def test_authorize_rejects_missing_wallet(self):
        with self.assertRaises(ValueError):
            adapter.build_f2pool_authorize({"worker": "rig"}, self.config)

    def test_v2_ack_negotiates_gzip(self):
        self.assertEqual(
            adapter.negotiated_proof_encoding({"id": 1, "result": True, "type": "v2"}, self.config),
            "gzip",
        )

    def test_plain_ack_negotiates_plain(self):
        self.assertEqual(
            adapter.negotiated_proof_encoding({"id": 1, "result": True}, self.config),
            "plain",
        )

    def test_explicit_encoding_overrides_auto_negotiation(self):
        config = adapter.AdapterConfig(proof_encoding="gzip")
        self.assertEqual(
            adapter.negotiated_proof_encoding({"type": "v1"}, config), "gzip"
        )

    def test_notify_injects_gzip_capability_and_preserves_job(self):
        message = {
            "id": None,
            "method": "mining.notify",
            "params": {
                "job_id": "108a6860",
                "height": 150096,
                "cert_version": 3,
                "header": "ab" * 76,
                "target": "00" * 32,
            },
        }
        result = adapter.decorate_notify(message, "gzip")
        self.assertEqual(result["params"]["proof_encodings"], ["gzip"])
        self.assertEqual(result["params"]["job_id"], "108a6860")
        self.assertEqual(result["params"]["target"], "00" * 32)
        self.assertNotIn("proof_encodings", message["params"])

    def test_notify_does_not_overwrite_pool_encoding_advertisement(self):
        message = {
            "method": "mining.notify",
            "params": {"job_id": "j1", "proof_encodings": ["none"]},
        }
        result = adapter.decorate_notify(message, "gzip")
        self.assertEqual(result["params"]["proof_encodings"], ["none"])

    def test_submit_keeps_only_f2pool_fields(self):
        raw = gzip.compress(b"PearlHash PlainProof test payload")
        proof = base64.b64encode(raw).decode("ascii")
        result = adapter.build_f2pool_submit(
            {
                "job_id": "108a6860",
                "plain_proof": proof,
                "jackpot": "not-a-pool-field",
                "adjustment_factor": "1.0",
                "proof_encoding": "gzip",
            },
            "gzip",
        )
        self.assertEqual(set(result), {"job_id", "plain_proof"})
        self.assertEqual(result["job_id"], "108a6860")
        self.assertEqual(base64.b64decode(result["plain_proof"]), raw)

    def test_submit_rejects_uncompressed_proof_when_gzip_selected(self):
        proof = base64.b64encode(b"not gzip").decode("ascii")
        with self.assertRaisesRegex(ValueError, "gzip-compressed"):
            adapter.build_f2pool_submit(
                {"job_id": "j1", "plain_proof": proof}, "gzip"
            )

    def test_submit_rejects_invalid_base64(self):
        with self.assertRaisesRegex(ValueError, "base64"):
            adapter.build_f2pool_submit(
                {"job_id": "j1", "plain_proof": "not base64!"}, "plain"
            )

    def test_submit_rejects_gzip_when_plain_selected(self):
        proof = base64.b64encode(gzip.compress(b"proof")).decode("ascii")
        with self.assertRaisesRegex(ValueError, "plain encoding"):
            adapter.build_f2pool_submit(
                {"job_id": "j1", "plain_proof": proof}, "plain"
            )

    def test_loopback_only_config(self):
        with self.assertRaisesRegex(ValueError, "loopback"):
            adapter.AdapterConfig.from_dict({"listen_host": "0.0.0.0"})

    def test_config_rejects_unknown_encoding(self):
        with self.assertRaisesRegex(ValueError, "plain and gzip"):
            adapter.AdapterConfig.from_dict({"encodings": ["gzip", "zstd"]})

    def test_local_response_shape(self):
        self.assertEqual(
            adapter.response_for_local(2),
            {"id": 2, "result": True, "error": None},
        )


if __name__ == "__main__":
    unittest.main()
