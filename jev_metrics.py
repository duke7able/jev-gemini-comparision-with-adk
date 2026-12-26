"""Shared live Jev timing and token-billing metrics for both demos."""
import os
from datetime import datetime, timezone
from decimal import Decimal
from time import perf_counter
from urllib.parse import urlparse

USD_TO_INR = Decimal("90")
STANDARD_RATE = Decimal("0.042")
PROMO_RATE = Decimal("0.021")
PROMO_START = datetime(2026, 12, 16, tzinfo=timezone.utc)
PROMO_END = datetime(2027, 1, 1, tzinfo=timezone.utc)
KNOWN_MODELS = {"jev-1.13.0", "jev-1.14.0", "jev-1.16.0"}


def _elapsed_ms(start):
    return (perf_counter() - start) * 1000


def _metadata_probe(client):
    """Measure a lightweight GET /v1/models, not an inference request."""
    from typesafe_sdk import RetryPolicy

    start = perf_counter()
    try:
        client.models.list(timeout=2.0, retry=RetryPolicy(max_retries=0))
    except Exception:
        # A failed optional measurement must not break live inference.
        return None
    return _elapsed_ms(start)


def _pricing(model, input_tokens, now, base_url):
    """Published TypeSafe API prices; no estimates for unknown providers/models."""
    host = urlparse(base_url).hostname
    if host not in ("api.typesafe.ai", "api.us.typesafe.ai") or model not in KNOWN_MODELS:
        return {
            "usd_per_million_input_tokens": None,
            "standard_usd_per_million_input_tokens": None,
            "price_note": "Unknown model or non-TypeSafe endpoint; no verified rate.",
            "estimated_cost_usd": None,
            "estimated_cost_inr": None,
        }

    promo = model == "jev-1.16.0" and PROMO_START <= now < PROMO_END
    multiplier = Decimal("1.1") if host == "api.us.typesafe.ai" else Decimal("1")
    rate = (PROMO_RATE if promo else STANDARD_RATE) * multiplier
    standard_rate = STANDARD_RATE * multiplier
    cost = Decimal(input_tokens) * rate / Decimal(1_000_000) if input_tokens is not None else None
    return {
        "usd_per_million_input_tokens": float(rate),
        "standard_usd_per_million_input_tokens": float(standard_rate),
        "usd_per_million_output_tokens": 0.0,
        "price_note": ("Jev 1.16 launch rate through 2026-12-31 UTC" if promo
                       else "Standard rate") + ("; US-only endpoint +10%" if multiplier > 1 else ""),
        "estimated_cost_usd": float(cost) if cost is not None else None,
        "estimated_cost_inr": float(cost * USD_TO_INR) if cost is not None else None,
    }


def measured_system_one(client, *, state, questions, requested_model):
    """One actual decision call plus optional, non-inference latency probes."""
    probe_enabled = os.getenv("JEV_NETWORK_PROBE", "1").strip().lower() not in {
        "0", "false", "no", "off"
    }
    # Warm the client's connection, then benchmark the decision and a lightweight
    # metadata GET over the same client. Both GETs are outside the decision timer.
    warmup = _metadata_probe(client) if probe_enabled else None
    request_time = datetime.now(timezone.utc)
    start = perf_counter()
    result = client.system_one(state=state, questions=questions)
    wall_ms = _elapsed_ms(start)
    baseline = _metadata_probe(client) if warmup is not None else None

    # The public API does not return a server/inference duration. The control
    # GET includes server handling and SDK overhead as well as network time.
    # Subtraction is therefore only a rough proxy, not measured model compute.
    estimated = (wall_ms - baseline
                 if baseline is not None and baseline <= wall_ms else None)
    usage = getattr(result, "usage", None)
    input_tokens = getattr(usage, "input_tokens", None)
    output_tokens = getattr(usage, "output_tokens", None)
    model = getattr(result, "model", None) or requested_model
    base_url = os.getenv("TYPESAFE_BASE_URL", "").strip() or "https://api.typesafe.ai"
    metrics = {
        "model": model,
        "latency": {
            "with_network_ms": round(wall_ms, 2),
            "metadata_warmup_ms": round(warmup, 2) if warmup is not None else None,
            "network_baseline_proxy_ms": round(baseline, 2) if baseline is not None else None,
            "estimated_without_network_ms": round(estimated, 2) if estimated is not None else None,
            "exact_model_inference_ms": None,
            "note": ("Decision wall time on a warmed client; GET /v1/models baseline "
                     "includes network, SDK and service handling. Subtraction is only "
                     "an estimate; exact inference timing is not exposed."
                     if baseline is not None else
                     "No reliable baseline; exact inference timing is not exposed."),
        },
        "tokens": {
            "input": input_tokens,
            "output": output_tokens,
            "total": input_tokens + output_tokens
            if input_tokens is not None and output_tokens is not None else None,
            "billable_input": input_tokens,
        },
        "cost": {
            "usd_to_inr": float(USD_TO_INR),
            **_pricing(model, input_tokens, request_time, base_url),
        },
    }
    return result, metrics
