"""GCG rules: preflight a GenAI request batch before any tokens are spent."""
import re

CHARS_PER_TOKEN = 4  # documented heuristic; real tokenizers differ by model
# Bounded quantifiers keep these patterns linear-time even on long,
# unbroken adversarial input (an unbounded `[A-Za-z0-9.-]+\.X{2,}` can
# backtrack catastrophically there).
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,255}\.[A-Za-z]{2,24}")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d -]{8,12}\d)(?!\d)")
SEV_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


class Finding:
    def __init__(self, rule, severity, message):
        self.rule = rule
        self.severity = severity
        self.message = message

    def line(self):
        return "[%-8s] %s %s" % (self.severity, self.rule, self.message)


def estimate_tokens(text):
    return max(1, (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN)


def request_cost(req, rates):
    in_cost = estimate_tokens(req["prompt"]) / 10000.0 * rates["input_per_10k"]
    out_cost = req["max_output_tokens"] / 10000.0 * rates["output_per_10k"]
    return in_cost + out_cost


def audit(config, requests):
    findings = []
    models = config["models"]
    budgets = config["budgets"]
    total = 0.0

    for i, req in enumerate(requests):
        name = req["model"]
        if name not in models:
            findings.append(Finding("GCG001", "CRITICAL",
                "request %d uses model '%s', which is not in the pricing "
                "config allowlist; cost cannot be controlled"
                % (i, name)))
            continue
        cost = request_cost(req, models[name])
        total += cost
        if cost > budgets["per_run_usd"]:
            findings.append(Finding("GCG002", "HIGH",
                "request %d on '%s' would cost about $%.4f, over the "
                "per-run budget of $%.4f"
                % (i, name, cost, budgets["per_run_usd"])))
        pii = []
        prompt = req["prompt"]
        if any(EMAIL_RE.search(tok) for tok in prompt.split()):
            pii.append("email")
        if PHONE_RE.search(prompt):
            pii.append("phone number")
        if pii:
            findings.append(Finding("GCG003", "HIGH",
                "request %d prompt contains an unredacted %s; scrub PII "
                "before sending it to a hosted model" % (i, " and ".join(pii))))

    if total > budgets["daily_usd"]:
        findings.append(Finding("GCG004", "CRITICAL",
            "batch total is about $%.4f, over the daily budget of $%.4f; "
            "the whole batch should be split or rejected"
            % (total, budgets["daily_usd"])))
    elif total > 0.8 * budgets["daily_usd"]:
        findings.append(Finding("GCG005", "MEDIUM",
            "batch total is about $%.4f, above 80%% of the daily budget "
            "($%.4f)" % (total, budgets["daily_usd"])))

    order = lambda f: SEV_ORDER.get(f.severity, 9)
    return sorted(findings, key=order), total
