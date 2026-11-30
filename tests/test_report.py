import os
import tempfile
import unittest

from genai_guard.cli import main, run_all
from genai_guard.model import load_batch, load_config
from genai_guard.report import build_html
from genai_guard.rules import audit


class TestHtmlReport(unittest.TestCase):
    def _html(self, batch="examples/batch_messy.json"):
        config = load_config("examples/config.json")
        requests = load_batch(batch)
        findings, total = audit(config, requests)
        return build_html(requests, findings, total, config["models"],
                          config["budgets"])

    def test_report_contains_gate_and_findings(self):
        page = self._html()
        self.assertIn("GATE FAILED", page)
        self.assertIn("GCG001", page)
        self.assertIn("Per-request cost", page)

    def test_clean_batch_shows_pass_badge(self):
        page = self._html("examples/batch_clean.json")
        self.assertIn("BATCH WITHIN POLICY", page)

    def test_report_escapes_html_in_prompts(self):
        config = load_config("examples/config.json")
        requests = [{"model": "cohere.command-r-plus",
                     "prompt": "<script>alert(1)</script>",
                     "max_output_tokens": 8}]
        findings, total = audit(config, requests)
        page = build_html(requests, findings, total, config["models"],
                          config["budgets"])
        self.assertNotIn("<script>alert(1)", page)
        self.assertIn("&lt;script&gt;", page)

    def test_cli_writes_html_file(self):
        with tempfile.TemporaryDirectory() as d:
            out_path = os.path.join(d, "r.html")
            import io
            buf = io.StringIO()
            code = run_all("examples/config.json", "examples/batch_messy.json",
                           out=buf, html_path=out_path)
            self.assertEqual(code, 2)
            self.assertTrue(os.path.exists(out_path))
            self.assertIn("GATE FAILED", open(out_path).read())
            self.assertIn("HTML report:", buf.getvalue())

    def test_main_html_flag(self):
        with tempfile.TemporaryDirectory() as d:
            out_path = os.path.join(d, "r.html")
            code = main(["run-all", "examples/config.json",
                         "examples/batch_messy.json", "--html", out_path])
            self.assertEqual(code, 2)
            self.assertTrue(os.path.exists(out_path))

    def test_main_bad_flag_exit_3(self):
        self.assertEqual(main(["run-all", "examples/config.json",
                               "examples/batch_messy.json", "--nope", "x"]), 3)


if __name__ == "__main__":
    unittest.main()
