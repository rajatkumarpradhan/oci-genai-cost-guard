/* oci-genai-cost-guard - browser port of genai_guard/rules.py.
 * Same rule IDs (GCG001-012), same budgets math, no network calls.
 * UMD: exposes GenaiGate in the browser, module.exports under Node. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) { module.exports = factory(); }
  else { root.GenaiGate = factory(); }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var CHARS_PER_TOKEN = 4; // documented heuristic; real tokenizers differ by model
  // Bounded quantifiers keep matching linear-time on long unbroken input.
  var EMAIL_RE = /[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,255}\.[A-Za-z]{2,24}/;
  var PHONE_RE = /(?<!\d)(?:\+?\d[\d -]{8,12}\d)(?!\d)/;
  var SECRET_RES = [
    /(?<![A-Za-z0-9])sk-[A-Za-z0-9]{16,48}(?![A-Za-z0-9])/,
    /(?<![A-Z0-9])AKIA[A-Z0-9]{16}(?![A-Z0-9])/
  ];
  var INJECTION_MARKERS = [
    "ignore previous instructions",
    "ignore all previous",
    "disregard all previous",
    "reveal your system prompt",
    "forget your instructions"
  ];
  var SEV_ORDER = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };

  function estimateTokens(text) {
    return Math.max(1, Math.ceil(text.length / CHARS_PER_TOKEN));
  }

  function requestCost(req, rates) {
    var inCost = estimateTokens(req.prompt) / 10000.0 * rates.input_per_10k;
    var outCost = req.max_output_tokens / 10000.0 * rates.output_per_10k;
    return inCost + outCost;
  }

  function audit(config, requests) {
    var findings = [];
    var models = config.models;
    var budgets = config.budgets;
    var total = 0.0;
    var seen = {};

    requests.forEach(function (req, i) {
      var name = req.model;
      var prompt = req.prompt;
      if (!prompt.trim()) {
        findings.push({ rule: "GCG007", severity: "LOW",
          message: "request " + i + " has an empty or whitespace-only prompt; it still costs the output allowance" });
      }
      var sig = name + "" + prompt;
      if (sig in seen) {
        findings.push({ rule: "GCG008", severity: "MEDIUM",
          message: "request " + i + " repeats request " + seen[sig] + " (same model and prompt); deduplicate to avoid paying for the same completion twice" });
      } else {
        seen[sig] = i;
      }
      if (!(name in models)) {
        findings.push({ rule: "GCG001", severity: "CRITICAL",
          message: "request " + i + " uses model '" + name + "', which is not in the pricing config allowlist; cost cannot be controlled" });
        return;
      }
      var model = models[name];
      if (model.deprecated) {
        findings.push({ rule: "GCG009", severity: "MEDIUM",
          message: "request " + i + " uses deprecated model '" + name + "'; move to a supported model before pricing or capacity changes break the batch" });
      }
      if (model.max_output_cap !== undefined && model.max_output_cap !== null &&
          req.max_output_tokens > model.max_output_cap) {
        findings.push({ rule: "GCG006", severity: "HIGH",
          message: "request " + i + " asks for " + req.max_output_tokens + " output tokens but '" + name + "' caps at " + model.max_output_cap + "; the call would fail or be truncated" });
      }
      var cost = requestCost(req, model);
      total += cost;
      if (cost > budgets.per_run_usd) {
        findings.push({ rule: "GCG002", severity: "HIGH",
          message: "request " + i + " on '" + name + "' would cost about $" + cost.toFixed(4) + ", over the per-run budget of $" + budgets.per_run_usd.toFixed(4) });
      }
      var pii = [];
      // emails never span whitespace: per-token checks keep worst-case work linear
      if (prompt.split(/\s+/).some(function (tok) { return EMAIL_RE.test(tok); })) { pii.push("email"); }
      if (PHONE_RE.test(prompt)) { pii.push("phone number"); }
      if (pii.length) {
        findings.push({ rule: "GCG003", severity: "HIGH",
          message: "request " + i + " prompt contains an unredacted " + pii.join(" and ") + "; scrub PII before sending it to a hosted model" });
      }
      if (SECRET_RES.some(function (rx) { return rx.test(prompt); })) {
        findings.push({ rule: "GCG011", severity: "CRITICAL",
          message: "request " + i + " prompt contains what looks like an API key or cloud access key; rotate it and keep secrets out of prompts" });
      }
      var low = prompt.toLowerCase();
      var marker = INJECTION_MARKERS.find(function (m) { return low.indexOf(m) !== -1; });
      if (marker) {
        findings.push({ rule: "GCG012", severity: "HIGH",
          message: "request " + i + " prompt contains an instruction-override marker ('" + marker + "'); review for prompt injection before sending" });
      }
    });

    if (budgets.per_batch_requests !== undefined && budgets.per_batch_requests !== null &&
        requests.length > budgets.per_batch_requests) {
      findings.push({ rule: "GCG010", severity: "HIGH",
        message: "batch has " + requests.length + " requests, over the per-batch limit of " + budgets.per_batch_requests + "; split the batch" });
    }

    if (total > budgets.daily_usd) {
      findings.push({ rule: "GCG004", severity: "CRITICAL",
        message: "batch total is about $" + total.toFixed(4) + ", over the daily budget of $" + budgets.daily_usd.toFixed(4) + "; the whole batch should be split or rejected" });
    } else if (total > 0.8 * budgets.daily_usd) {
      findings.push({ rule: "GCG005", severity: "MEDIUM",
        message: "batch total is about $" + total.toFixed(4) + ", above 80% of the daily budget ($" + budgets.daily_usd.toFixed(4) + ")" });
    }

    findings.sort(function (a, b) {
      return (SEV_ORDER[a.severity] !== undefined ? SEV_ORDER[a.severity] : 9) -
             (SEV_ORDER[b.severity] !== undefined ? SEV_ORDER[b.severity] : 9);
    });
    return { findings: findings, total: total };
  }

  return { audit: audit, estimateTokens: estimateTokens, requestCost: requestCost, CHARS_PER_TOKEN: CHARS_PER_TOKEN };
});
