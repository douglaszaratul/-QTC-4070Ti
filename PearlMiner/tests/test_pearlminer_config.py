import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).parents[1]


class PearlMinerConfigTests(unittest.TestCase):
    def test_runtime_template_uses_only_f2pool_and_no_donation(self):
        config = json.loads((ROOT / "config" / "pearlminer-f2pool.template.json").read_text(encoding="utf-8"))
        self.assertEqual(config["pool_ids"], {"primary": 0, "donate": None})
        self.assertEqual(len(config["pools"]), 1)
        pool = config["pools"][0]
        self.assertEqual((pool["url"], pool["port"]), ("127.0.0.1", 15501))
        self.assertEqual(pool["protocol"], "pearlhash")
        self.assertTrue(pool["use_subscribe"])
        self.assertEqual(pool["pearlhash_target_format"], "jackpot")
        self.assertEqual(pool["login"], "YOUR_F2POOL_ACCOUNT.YOUR_WORKER")
        self.assertEqual(config["job"], {"algo": "pearlhash", "dev": "gpu1"})
        self.assertEqual(config["algo_params"]["pearlhash"]["backend"], "native")
        self.assertEqual(config["bench_algo_params"], 0)
        self.assertEqual(config["gpu_tune"], 0)

    def test_adapter_config_is_loopback_and_uses_f2pool_v2_metadata(self):
        config = json.loads((ROOT / "config" / "f2pool-adapter.json").read_text(encoding="utf-8"))
        self.assertEqual(config["listen_host"], "127.0.0.1")
        self.assertEqual(config["listen_port"], 15501)
        self.assertEqual((config["upstream_host"], config["upstream_port"]), ("pearl.f2pool.com", 5500))
        self.assertEqual((config["socks5_host"], config["socks5_port"]), ("127.0.0.1", 17906))
        self.assertEqual(config["agent"], "PearlMiner/0.1.0")
        self.assertEqual(config["devices"], [0])
        self.assertEqual(config["encodings"], ["plain", "gzip"])
        self.assertEqual(config["device_type"], "gpu")
        self.assertEqual(config["proof_encoding"], "auto")
        self.assertEqual(config["target_format"], "jackpot")

    def test_private_runtime_assets_are_gitignored(self):
        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for entry in ("proxy/", "third_party/", "logs/", "f2pool-account.txt"):
            self.assertIn(entry, ignored)


if __name__ == "__main__":
    unittest.main()
