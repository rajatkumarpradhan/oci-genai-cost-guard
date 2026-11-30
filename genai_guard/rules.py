"""GCG rules: preflight a GenAI request batch before any tokens are spent."""
import re

CHARS_PER_TOKEN = 4  # documented heuristic; real tokenizers differ by model
# Bounded quantifiers keep these patterns linear-time even on long,
# unbroken adversarial input (an unbounded `[A-Za-z0-9.-]+\.X{2,}` can
# backtrack catastrophically there).
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,255}\.[A-Za-z]{2,24}")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d -]{8,12}\d)(?!\d)")
# Secret-looking tokens that should never reach a hosted model. Kept to two
# well-known shapes so false positives stay rare.
SECRET_RES = [
    re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9]{16,48}(?![A-Za-z0-9])"),
    re.compile(r"(?<![A-Z0-9])AKIA[A-Z0-9]{16}(?![A-Z0-9])"),
]
# Case-insensitive prompt-injection markers. Conservative substrings; a hit
# means the batch operator should review the prompt, not proof of an attack.
INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous",
    "disregard all previous",
    "reveal your system prompt",
    "forget your instructions",
)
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
    """Return (findings, total_cost) sorted by severity.

    config may optionally carry, per model: "max_output_cap" (int tokens)
    and "deprecated" (bool); and in budgets: "per_batch_requests" (int).
    Older configs without those keys audit exactly as before.
    """
    findings = []
    models = config["models"]
    budgets = config["budgets"]
    total = 0.0
    seen = {}

    for i, req in enumerate(requests):
        name = req["model"]
        prompt = req["prompt"]
        if not prompt.strip():
            findings.append(Finding("GCG007", "LOW",
                "request %d has an empty or whitespace-only prompt; it still "
                "costs the output allowance" % i))
        sig = (name, prompt)
        if sig in seen:
            findings.append(Finding("GCG008", "MEDIUM",
                "request %d repeats request %d (same model and prompt); "
                "deduplicate to avoid paying for the same completion twice"
                % (i, seen[sig])))
        else:
            seen[sig] = i
        if name not in models:
            findings.append(Finding("GCG001", "CRITICAL",
                "request %d uses model '%s', which is not in the pricing "
                "config allowlist; cost cannot be controlled"
                % (i, name)))
            continue
        model = models[name]
        if model.get("deprecated"):
            findings.append(Finding("GCG009", "MEDIUM",
                "request %d uses deprecated model '%s'; move to a supported "
                "model before pricing or capacity changes break the batch"
                % (i, name)))
        cap = model.get("max_output_cap")
        if cap is not None and req["max_output_tokens"] > cap:
            findings.append(Finding("GCG006", "HIGH",
                "request %d asks for %d output tokens but '%s' caps at %d; "
                "the call would fail or be truncated"
                % (i, req["max_output_tokens"], name, cap)))
        cost = request_cost(req, model)
        total += cost
        if cost > budgets["per_run_usd"]:
            findings.append(Finding("GCG002", "HIGH",
                "request %d on '%s' would cost about $%.4f, over the "
                "per-run budget of $%.4f"
                % (i, name, cost, budgets["per_run_usd"])))
        pii = []
        if any(EMAIL_RE.search(tok) for tok in prompt.split()):
            pii.append("email")
        if PHONE_RE.search(prompt):
            pii.append("phone number")
        if pii:
            findings.append(Finding("GCG003", "HIGH",
                "request %d prompt contains an unredacted %s; scrub PII "
                "before sending it to a hosted model" % (i, " and ".join(pii))))
        if any(rx.search(prompt) for rx in SECRET_RES):
            findings.append(Finding("GCG011", "CRITICAL",
                "request %d prompt contains what looks like an API key or "
                "cloud access key; rotate it and keep secrets out of prompts"
                % i))
        low = prompt.lower()
        marker = next((m for m in INJECTION_MARKERS if m in low), None)
        if marker:
            findings.append(Finding("GCG012", "HIGH",
                "request %d prompt contains an instruction-override marker "
                "('%s'); review for prompt injection before sending"
                % (i, marker)))

    max_batch = budgets.get("per_batch_requests")
    if max_batch is not None and len(requests) > max_batch:
        findings.append(Finding("GCG010", "HIGH",
            "batch has %d requests, over the per-batch limit of %d; split "
            "the batch" % (len(requests), max_batch)))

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
