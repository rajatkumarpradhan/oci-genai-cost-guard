"""Command line: python -m genai_guard run-all CONFIG_JSON BATCH_JSON"""
import sys

from .model import ModelError, load_batch, load_config
from .rules import audit

USAGE = "usage: python -m genai_guard run-all CONFIG_JSON BATCH_JSON"


def run_all(config_path, batch_path, out=None):
    out = out or sys.stdout
    config = load_config(config_path)
    batch = load_batch(batch_path)
    findings, total = audit(config, batch)
    out.write("GenAI cost guard - %d request(s), estimated total $%.4f\n"
              % (len(batch), total))
    for f in findings:
        out.write(f.line() + "\n")
    hard = sum(1 for f in findings if f.severity in ("CRITICAL", "HIGH"))
    if hard:
        out.write("RESULT: gate failed - %d CRITICAL/HIGH / %d total "
                  "finding(s) (exit code 2)\n" % (hard, len(findings)))
        return 2
    out.write("RESULT: batch within policy (exit code 0)\n")
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 3 or argv[0] != "run-all":
        print(USAGE, file=sys.stderr)
        return 3
    try:
        return run_all(argv[1], argv[2])
    except ModelError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 3
