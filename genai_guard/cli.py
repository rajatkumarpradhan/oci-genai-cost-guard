"""Command line: python -m genai_guard run-all CONFIG_JSON BATCH_JSON [--html FILE]"""
import sys

from .model import ModelError, load_batch, load_config
from .report import build_html
from .rules import audit

USAGE = ("usage: python -m genai_guard run-all CONFIG_JSON BATCH_JSON "
         "[--html REPORT.html]")


def run_all(config_path, batch_path, out=None, html_path=None):
    out = out or sys.stdout
    config = load_config(config_path)
    batch = load_batch(batch_path)
    findings, total = audit(config, batch)
    out.write("GenAI cost guard - %d request(s), estimated total $%.4f\n"
              % (len(batch), total))
    for f in findings:
        out.write(f.line() + "\n")
    hard = sum(1 for f in findings if f.severity in ("CRITICAL", "HIGH"))
    if html_path:
        with open(html_path, "w") as fh:
            fh.write(build_html(batch, findings, total, config["models"],
                                config["budgets"]))
        out.write("HTML report: %s\n" % html_path)
    if hard:
        out.write("RESULT: gate failed - %d CRITICAL/HIGH / %d total "
                  "finding(s) (exit code 2)\n" % (hard, len(findings)))
        return 2
    out.write("RESULT: batch within policy (exit code 0)\n")
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 3 or argv[0] != "run-all":
        print(USAGE, file=sys.stderr)
        return 3
    rest = argv[3:]
    html_path = None
    if rest:
        if len(rest) == 2 and rest[0] == "--html":
            html_path = rest[1]
        else:
            print(USAGE, file=sys.stderr)
            return 3
    try:
        return run_all(argv[1], argv[2], html_path=html_path)
    except ModelError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 3
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 3
