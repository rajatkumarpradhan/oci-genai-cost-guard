"""Load pricing config and a request batch (simulated inputs).

config.json: {"models": {name: {"input_per_10k": <usd>, "output_per_10k":
<usd>}}, "budgets": {"per_run_usd": <usd>, "daily_usd": <usd>}}
Rates are example figures the operator edits to match current OCI Generative
AI pricing; the tool never fetches pricing.

batch.json: {"requests": [{"model", "prompt", "max_output_tokens", "meta"?}]}
"""
import json


class ModelError(ValueError):
    pass


def _num(raw, what, minimum=0.0):
    if not isinstance(raw, (int, float)) or isinstance(raw, bool) \
            or raw < minimum:
        raise ModelError("%s must be a number >= %s" % (what, minimum))
    return float(raw)


def load_config(path):
    try:
        with open(path) as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        raise ModelError("missing file: %s" % path)
    except json.JSONDecodeError as exc:
        raise ModelError("bad JSON in %s: %s" % (path, exc))
    if not isinstance(doc, dict):
        raise ModelError("config must be an object")
    models = doc.get("models")
    if not isinstance(models, dict) or not models:
        raise ModelError("config needs a non-empty 'models' object")
    for name, rates in models.items():
        for key in ("input_per_10k", "output_per_10k"):
            if key not in rates:
                raise ModelError("model %r missing rate %r" % (name, key))
            _num(rates[key], "model %r %s" % (name, key))
        if "max_output_cap" in rates:
            _num(rates["max_output_cap"], "model %r max_output_cap" % name,
                 minimum=1)
        if "deprecated" in rates and not isinstance(rates["deprecated"], bool):
            raise ModelError("model %r deprecated must be true or false" % name)
    budgets = doc.get("budgets")
    if not isinstance(budgets, dict):
        raise ModelError("config needs a 'budgets' object")
    for key in ("per_run_usd", "daily_usd"):
        if key not in budgets:
            raise ModelError("budgets missing %r" % key)
        _num(budgets[key], "budgets.%s" % key, minimum=0.000001)
    if "per_batch_requests" in budgets:
        _num(budgets["per_batch_requests"], "budgets.per_batch_requests",
             minimum=1)
    return {"models": models, "budgets": budgets}


def load_batch(path):
    try:
        with open(path) as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        raise ModelError("missing file: %s" % path)
    except json.JSONDecodeError as exc:
        raise ModelError("bad JSON in %s: %s" % (path, exc))
    if not isinstance(doc, dict) or not isinstance(doc.get("requests"), list):
        raise ModelError("batch needs a 'requests' list")
    out = []
    for i, r in enumerate(doc["requests"]):
        if not isinstance(r, dict):
            raise ModelError("request %d is not an object" % i)
        for field in ("model", "prompt", "max_output_tokens"):
            if field not in r:
                raise ModelError("request %d missing field %r" % (i, field))
        if not isinstance(r["prompt"], str):
            raise ModelError("request %d prompt must be a string" % i)
        out.append({
            "model": str(r["model"]),
            "prompt": r["prompt"],
            "max_output_tokens": int(_num(r["max_output_tokens"],
                                          "request %d max_output_tokens" % i,
                                          minimum=1)),
        })
    return out
