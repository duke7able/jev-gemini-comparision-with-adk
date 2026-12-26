"""One Jev API call, three typed decisions. No agent framework."""
import json
import os
import sys

from dotenv import load_dotenv
from typesafe_sdk import Choice, Noul, Score, TypeSafeClient

from jev_metrics import measured_system_one

load_dotenv()

DEFAULT_MESSAGE = "I was charged twice for my subscription. Please resolve this today."


def main():
    message = " ".join(sys.argv[1:]) or DEFAULT_MESSAGE
    questions = {
        "department": Choice(
            instructions="Which one team owns the main request?",
            criteria={
                "billing": "Payments, invoices, refunds, subscription charges.",
                "technical": "Software bugs, outages, integrations and access problems.",
                "sales": "Pricing, trial, product demo and purchase questions.",
                "other": "No clear owner or multiple equally relevant teams.",
            },
        ),
        "urgent": Noul(instructions="Does the customer explicitly express urgency?"),
        "frustration": Score(
            instructions="How frustrated does the customer sound?",
            criteria=["Neutral", "Concerned", "Frustrated", "Very upset"],
        ),
    }

    model = os.getenv("JEV_MODEL", "jev-1.16.0")
    with TypeSafeClient(model=model) as client:
        result, metrics = measured_system_one(
            client, state={"customer_message": message}, questions=questions, requested_model=model,
        )

    department = result.choices["department"]
    urgency = result.nouls["urgent"]
    frustration = result.scores["frustration"]
    print(json.dumps({
        "input": message,
        "selected_department": department.choice,
        "department_probabilities": dict(department.probabilities),
        "department_confidence": department.confidence,
        "urgent_probability": urgency.noul,
        "frustration_score": frustration.score,
        "frustration_probabilities": dict(frustration.probabilities),
        "wall_clock_ms": metrics["latency"]["with_network_ms"],
        "jev_metrics": metrics,
    }, indent=2))


if __name__ == "__main__":
    main()
