import json
import os
import tempfile
import unittest

from genai_guard.model import ModelError, load_batch, load_config


def _write(payload):
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w") as fh:
        json.dump(payload, fh)
    return path


class TestLoadConfig(unittest.TestCase):
    def test_load_ok(self):
        c = load_config("examples/config.json")
        self.assertEqual(len(c["models"]), 3)
        self.assertEqual(c["budgets"]["daily_usd"], 0.50)

    def test_rejects_missing_file(self):
        with self.assertRaises(ModelError):
            load_config("/no/such.json")

    def test_rejects_bad_json(self):
        fd, path = tempfile.mkstemp(suffix=".json")
        os.write(fd, b"{nope")
        os.close(fd)
        with self.assertRaises(ModelError):
            load_config(path)

    def test_rejects_missing_models(self):
        with self.assertRaises(ModelError):
            load_config(_write({"budgets": {"per_run_usd": 1,
                                            "daily_usd": 2}}))

    def test_rejects_missing_rate(self):
        with self.assertRaises(ModelError):
            load_config(_write({
                "models": {"m": {"input_per_10k": 1}},
                "budgets": {"per_run_usd": 1, "daily_usd": 2}}))

    def test_rejects_bad_budget(self):
        with self.assertRaises(ModelError):
            load_config(_write({
                "models": {"m": {"input_per_10k": 1, "output_per_10k": 1}},
                "budgets": {"per_run_usd": 0, "daily_usd": 2}}))


class TestLoadBatch(unittest.TestCase):
    def test_load_ok(self):
        b = load_batch("examples/batch_messy.json")
        self.assertEqual(len(b), 4)

    def test_rejects_missing_requests(self):
        with self.assertRaises(ModelError):
            load_batch(_write({"nope": []}))

    def test_rejects_missing_field(self):
        with self.assertRaises(ModelError):
            load_batch(_write({"requests": [{"model": "m"}]}))

    def test_rejects_bad_output_tokens(self):
        with self.assertRaises(ModelError):
            load_batch(_write({"requests": [
                {"model": "m", "prompt": "x", "max_output_tokens": 0}]}))


if __name__ == "__main__":
    unittest.main()
