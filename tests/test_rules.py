import unittest

from genai_guard.model import load_batch, load_config
from genai_guard.rules import audit, estimate_tokens, request_cost


class TestMessy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.findings, cls.total = audit(load_config("examples/config.json"),
                                        load_batch("examples/batch_messy.json"))

    def _rule(self, rule):
        return [f for f in self.findings if f.rule == rule]

    def test_unknown_model_is_critical(self):
        f = self._rule("GCG001")
        self.assertEqual(len(f), 1)
        self.assertIn("gpt-5-ultra", f[0].message)

    def test_per_run_budget_breach(self):
        f = self._rule("GCG002")
        self.assertEqual(len(f), 1)
        self.assertIn("cohere.command-r-plus", f[0].message)

    def test_pii_flagged(self):
        f = self._rule("GCG003")
        self.assertEqual(len(f), 1)
        self.assertIn("email", f[0].message)
        self.assertIn("phone", f[0].message)

    def test_daily_budget_breach_is_critical(self):
        f = self._rule("GCG004")
        self.assertEqual(len(f), 1)

    def test_sorted_critical_first(self):
        order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        keys = [order[f.severity] for f in self.findings]
        self.assertEqual(keys, sorted(keys))

    def test_output_cap_breach(self):
        f = self._rule("GCG006")
        self.assertEqual(len(f), 1)
        self.assertIn("50000", f[0].message)

    def test_total_count(self):
        self.assertEqual(len(self.findings), 5)


class TestEstimation(unittest.TestCase):
    def test_token_estimation_rounds_up(self):
        self.assertEqual(estimate_tokens(""), 1)
        self.assertEqual(estimate_tokens("abcd"), 1)
        self.assertEqual(estimate_tokens("abcde"), 2)

    def test_cost_math(self):
        rates = {"input_per_10k": 0.03, "output_per_10k": 0.15}
        req = {"prompt": "a" * 40000, "max_output_tokens": 10000}
        # 10000 input tokens -> $0.03; 10000 output -> $0.15
        self.assertAlmostEqual(request_cost(req, rates), 0.18, places=6)

    def test_budget_boundary_clean(self):
        config = load_config("examples/config.json")
        batch = load_batch("examples/batch_clean.json")
        self.assertEqual(audit(config, batch)[0], [])

    def test_phone_not_flagged_for_short_digits(self):
        config = load_config("examples/config.json")
        findings, _ = audit(config, [
            {"model": "cohere.command-r",
             "prompt": "order 12345 shipped", "max_output_tokens": 10}])
        self.assertEqual(findings, [])


class TestClean(unittest.TestCase):
    def test_clean_batch_has_no_findings(self):
        findings, _ = audit(load_config("examples/config.json"),
                            load_batch("examples/batch_clean.json"))
        self.assertEqual(findings, [])


if __name__ == "__main__":
    unittest.main()
