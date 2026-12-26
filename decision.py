"""Jev selects both the specialist and the model tier in one API call."""
import os

from typesafe_sdk import Choice, TypeSafeClient

from jev_metrics import measured_system_one

from .policy import choose_route

AGENT_CRITERIA = {
    "billing": "Invoices, payments, duplicate charges, refunds, subscription billing.",
    "technical": "Bugs, API errors, integration failures, access or technical debugging.",
    "sales": "Pre-purchase pricing, product fit, demos or trial questions.",
    "general": "Unclear, unrelated, or equally important issues spanning multiple teams.",
}

TIER_CRITERIA = {
    "fast": "Straightforward request requiring a short routine answer or simple policy lookup.",
    "strong": "Complex diagnosis, multi-step reasoning, multiple constraints or substantial ambiguity.",
}


def classify(message: str):
    questions = {
        "specialist": Choice(
            instructions="Which single specialist is best suited to the user's main request?",
            criteria=AGENT_CRITERIA,
        ),
        "model_tier": Choice(
            instructions="How much reasoning does resolving this request require?",
            criteria=TIER_CRITERIA,
        ),
    }
    model = os.getenv("JEV_MODEL", "jev-1.16.0")
    with TypeSafeClient(model=model) as client:
        result, metrics = measured_system_one(
            client, state={"user_request": message}, questions=questions, requested_model=model,
        )

    specialist = result.choices["specialist"]
    tier = result.choices["model_tier"]
    specialist_probs = dict(specialist.probabilities)
    tier_probs = dict(tier.probabilities)

    route = choose_route(
        specialist.choice, specialist_probs, tier.choice, tier_probs,
        route_threshold=float(os.getenv("ROUTE_THRESHOLD", "0.75")),
        tier_threshold=float(os.getenv("TIER_THRESHOLD", "0.75")),
    )
    trace = {
        "jev_ms": metrics["latency"]["with_network_ms"],
        "jev_metrics": metrics,
        "agent_choice": specialist.choice,
        "agent_probabilities": specialist_probs,
        "tier_choice": tier.choice,
        "tier_probabilities": tier_probs,
        "policy": route.to_dict(),
    }
    return route, trace
