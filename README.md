# oci-genai-cost-guard

**Category: custom portfolio tool (GenAI theme).** A standalone offline
preflight gate for LLM request batches, built around OCI Generative AI
concepts. Not wired to built-in OCI services; no hosted model is ever called.

## Problem it solves

Before a batch of prompts goes to a hosted generative model, someone should
answer three questions: can we even price this model, what will the batch
cost against our budgets, and is any prompt leaking personal data? This tool
answers all three offline and fails the gate when any answer is bad, so a
runaway or leaky batch never spends a token.

## What it checks

- **GCG001 (CRITICAL)** - request uses a model outside the pricing config
  allowlist; cost cannot be controlled.
- **GCG002 (HIGH)** - single request would exceed the per-run budget.
- **GCG003 (HIGH)** - prompt contains unredacted PII (email or phone
  pattern) headed to a hosted model.
- **GCG004 (CRITICAL)** - batch total exceeds the daily budget.
- **GCG005 (MEDIUM)** - batch total crosses 80% of the daily budget.

## How estimation works (honest limits)

- Token count is a documented heuristic (`chars / 4`, rounded up). Real
  tokenizers differ per model; this is a guard rail, not an invoice.
- Rates in `examples/config.json` are **example figures** in the shape of OCI
  Generative AI per-10k-token pricing. An operator edits them to current
  published rates; the tool never fetches pricing and never calls a model.
- PII detection is two regexes (email, phone). It catches obvious leaks, not
  every kind of personal data.
- All inputs are simulated JSON files. Nothing touches a live tenancy or a
  hosted model.

## Layout

```
genai_guard/  model.py (loading/validation) rules.py (GCG001-005) cli.py
examples/     config.json, batch_messy.json (gate fails), batch_clean.json
tests/        25 unit tests (model, rules, cli)
```

## Run

```
python -m genai_guard run-all examples/config.json examples/batch_messy.json
# 4 findings, exit 2
python -m genai_guard run-all examples/config.json examples/batch_clean.json
# clean, exit 0
```

Exit codes: 0 = within policy; 2 = CRITICAL/HIGH finding; 3 = usage/input
error.

## Test

```
python -m unittest discover -s tests
# Ran 25 tests - OK
```

CI runs the same commands on Python 3.10-3.12 and replays both demo gates.
