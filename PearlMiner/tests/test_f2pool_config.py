import json
import pathlib
import unittest

CONFIG = pathlib.Path(__file__).parents[1] / "config" / "f2pool.experimental-generic.json"


class F2PoolConfigTests(unittest.TestCase):
    def test_only_f2pool_primary_and_no_donation_pool(self):
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(config["pool_ids"], {"primary": 0, "donate": None})
        self.assertEqual(len(config["pools"]), 1)
        pool = config["pools"][0]
        self.assertEqual(pool["url"], "pearl.f2pool.com")
        self.assertEqual(pool["port"], 5500)
        self.assertEqual(pool["protocol"], "pearlhash")
        self.assertTrue(pool["use_subscribe"])
        self.assertEqual(pool["login"], "YOUR_F2POOL_ACCOUNT.YOUR_WORKER")
        self.assertEqual(config["job"]["algo"], "pearlhash")
        self.assertEqual(config["algo_params"]["pearlhash"]["backend"], "native")
        self.assertEqual(config["bench_algo_params"], 0)

    def test_config_has_no_extra_donation_or_backup_pool(self):
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        self.assertIsNone(config["pool_ids"]["donate"])
        self.assertEqual(len(config["pools"]), 1)


if __name__ == "__main__":
    unittest.main()
