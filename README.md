# oci-genai-cost-guard

**Category: custom portfolio tool (GenAI theme).** A standalone offline
preflight gate for LLM request batches, built around OCI Generative AI
concepts. Not wired to built-in OCI services; no hosted model is ever called.

## Problem it solves

Before a batch of prompts goes to a hosted generative model, someone should
answer four questions: can we even price this model, what will the batch
cost against our budgets, is any prompt leaking personal data or secrets,
and does any request look malformed, duplicated, or jailbreak-shaped? This
tool answers all four offline and fails the gate when any answer is bad, so
a runaway or leaky batch never spends a token.

## Try it in the browser

**Playground:** <https://rajatkumarpradhan.github.io/oci-genai-cost-guard/>

The page runs the same GCG001-GCG012 audit as the CLI (the rule logic is
ported verbatim to `docs/gate.js`) against the shipped messy and clean
example batches, entirely client-side.

## What it checks

- **GCG001 (CRITICAL)** - request uses a model outside the pricing config
  allowlist; cost cannot be controlled.
- **GCG002 (HIGH)** - single request would exceed the per-run budget.
- **GCG003 (HIGH)** - prompt contains unredacted PII (email or phone
  pattern) headed to a hosted model.
- **GCG004 (CRITICAL)** - batch total exceeds the daily budget.
- **GCG005 (MEDIUM)** - batch total crosses 80% of the daily budget.
- **GCG006 (HIGH)** - requested `max_output_tokens` is above the model's
  configured output cap; the call would fail or be truncated.
- **GCG007 (LOW)** - empty or whitespace-only prompt; it still costs the
  output allowance.
- **GCG008 (MEDIUM)** - exact duplicate request in the same batch (same
  model and prompt); deduplicate instead of paying twice.
- **GCG009 (MEDIUM)** - request uses a model flagged `deprecated` in the
  pricing config.
- **GCG010 (HIGH)** - batch exceeds the configured per-batch request limit.
- **GCG011 (CRITICAL)** - prompt contains a secret-looking token (OpenAI
  `sk-...` or AWS `AKIA...` shape); rotate it and keep secrets out of
  prompts.
- **GCG012 (HIGH)** - prompt contains an instruction-override marker
  ("ignore previous instructions", ...); review for prompt injection.

## HTML report

```
python -m genai_guard run-all examples/config.json examples/batch_messy.json \
  --html report.html
```

Writes a standalone dark report page (gate verdict banner, severity cards,
findings table, per-request cost table with escaped prompt previews). No
assets, no JavaScript, safe to email or archive.

## How estimation works (honest limits)

- Token count is a documented heuristic (`chars / 4`, rounded up). Real
  tokenizers differ per model; this is a guard rail, not an invoice.
- Rates in `examples/config.json` are **example figures** in the shape of OCI
  Generative AI per-10k-token pricing. An operator edits them to current
  published rates; the tool never fetches pricing and never calls a model.
- PII detection is two regexes (email, phone), secret detection is two
  well-known key shapes, and injection detection is a conservative substring
  list. They catch obvious leaks and common override phrasing, not every
  kind of personal data, credential, or jailbreak.
- `max_output_cap`, `deprecated`, and `per_batch_requests` are optional
  config fields; configs without them audit exactly like the original five
  rules.
- All inputs are simulated JSON files. Nothing touches a live tenancy or a
  hosted model.

## Layout

```
genai_guard/  model.py (loading/validation) rules.py (GCG001-012)
              report.py (HTML report) cli.py
examples/     config.json, batch_messy.json (gate fails), batch_clean.json
tests/        50 unit tests (model, rules v1+v2, cli, HTML report)
docs/         index.html + gate.js - the browser playground (GitHub Pages)
```

## Run

```
python -m genai_guard run-all examples/config.json examples/batch_messy.json
# 5 findings, exit 2
python -m genai_guard run-all examples/config.json examples/batch_clean.json
# clean, exit 0
```

Exit codes: 0 = within policy; 2 = CRITICAL/HIGH finding; 3 = usage/input
error.

## Test

```
python -m unittest discover -s tests
# Ran 50 tests - OK
```

CI runs the same commands on Python 3.10-3.12 and replays both demo gates.
