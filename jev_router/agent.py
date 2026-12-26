"""A real ADK custom orchestrator; Jev replaces the LLM router."""
import asyncio
import json
import logging
import os
from collections.abc import AsyncGenerator
from pathlib import Path

from dotenv import load_dotenv
from google.adk.agents import Agent, BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions

from .decision import classify
from .policy import Route

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
logger = logging.getLogger(__name__)

FAST_MODEL = os.getenv("GEMINI_FAST_MODEL", "gemini-3.5-flash-lite")
STRONG_MODEL = os.getenv("GEMINI_STRONG_MODEL", "gemini-3.8-flash")


# Read-only, fictional demo tools. No real customer data or side effects.
def lookup_billing_policy() -> dict:
    """Return the fictional support team's billing policy."""
    return {
        "duplicate_charge": "Confirm matching transaction references, then escalate for review.",
        "refund": "An authorized billing representative must verify eligibility and approve.",
    }


def lookup_technical_runbook() -> dict:
    """Return the fictional integration troubleshooting runbook."""
    return {
        "sync_failure": ["Check last successful sync.", "Verify permissions and authentication.",
                         "Inspect response status and logs.", "Retry only after identifying the cause."],
        "rate_limit": "Respect Retry-After and use exponential backoff.",
    }


def lookup_plan_catalog() -> dict:
    """Return the fictional product's plan catalog."""
    return {
        "starter": "Core CRM and contact management",
        "team": "Team collaboration and integrations",
        "enterprise": "Custom deployment and controls; contact sales",
    }


SPECS = {
    "billing": ("You handle billing requests. Use the billing policy tool when helpful. "
                "Do not promise, initiate, or approve refunds.", [lookup_billing_policy]),
    "technical": ("You troubleshoot software issues. Use the runbook when helpful. "
                  "Ask for missing diagnostic details; do not fabricate logs.", [lookup_technical_runbook]),
    "sales": ("You answer product and plan questions. Use the fictional catalog; "
              "do not invent plan prices or make commitments.", [lookup_plan_catalog]),
    "general": ("When the request is ambiguous, ask a focused clarifying question. "
                "For a multi-team issue, identify the necessary handoffs. Never invent account details.", []),
}


def make_specialists() -> list[Agent]:
    return [
        Agent(
            name=f"{specialty}_{tier}",
            model=model,
            description=f"{specialty} specialist using the {tier} model",
            instruction=instruction,
            tools=tools,
            disallow_transfer_to_parent=True,
            disallow_transfer_to_peers=True,
        )
        for specialty, (instruction, tools) in SPECS.items()
        for tier, model in (("fast", FAST_MODEL), ("strong", STRONG_MODEL))
        if not (specialty == "general" and tier == "fast")
    ]


class JevRouter(BaseAgent):
    """A custom ADK root agent; never generates language itself."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        user_content = ctx.user_content
        message = "\n".join(
            part.text for part in (user_content.parts or [])
            if part.text
        ) if user_content else ""

        try:
            # The sync SDK call runs off the async ADK event loop.
            route, trace = await asyncio.to_thread(classify, message)
        except Exception as exc:
            # Conservative fallback: no privileged action and no silent auto-routing.
            logger.warning("Jev request failed (%s); using general/strong fallback.", type(exc).__name__)
            route = Route("general", "strong", "decision API unavailable")
            trace = {"policy": route.to_dict(), "router_error": type(exc).__name__}

        selected = next(a for a in self.sub_agents if a.name == route.agent_name)
        trace["selected_model"] = FAST_MODEL if route.tier == "fast" else STRONG_MODEL
        trace["selected_agent"] = selected.name
        print("\n[JEV ROUTER]\n" + json.dumps(trace, indent=2), flush=True)

        # This state update makes the routing metadata inspectable in ADK traces.
        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            actions=EventActions(state_delta={"routing_trace": trace}),
        )

        # Only the chosen, preconfigured ADK agent executes.
        async for event in selected.run_async(ctx):
            yield event


root_agent = JevRouter(
    name="jev_router",
    description="Jev-based model-tier and specialist selection",
    sub_agents=make_specialists(),
)
