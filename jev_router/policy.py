"""Deterministic policy: validate decisions, then select an allowed agent."""
from dataclasses import dataclass, asdict
from typing import Mapping

AGENTS = frozenset({"billing", "technical", "sales", "general"})
TIERS = frozenset({"fast", "strong"})


@dataclass(frozen=True)
class Route:
    agent: str
    tier: str
    reason: str

    @property
    def agent_name(self) -> str:
        return f"{self.agent}_{self.tier}"

    def to_dict(self):
        return {**asdict(self), "agent_name": self.agent_name}


def choose_route(
    agent: str,
    agent_probs: Mapping[str, float],
    tier: str,
    tier_probs: Mapping[str, float],
    route_threshold: float = 0.75,
    tier_threshold: float = 0.75,
) -> Route:
    """Threshold the selected option's probability, not SDK confidence."""
    if not (0 <= route_threshold <= 1 and 0 <= tier_threshold <= 1):
        raise ValueError("Thresholds must be in [0, 1].")
    if agent not in AGENTS or tier not in TIERS:
        return Route("general", "strong", "invalid decision")
    agent_p = agent_probs.get(agent, 0.0)
    tier_p = tier_probs.get(tier, 0.0)
    if not (0 <= agent_p <= 1 and 0 <= tier_p <= 1):
        return Route("general", "strong", "invalid probabilities")
    if agent == "general" or agent_p < route_threshold:
        return Route("general", "strong", "ambiguous destination; clarify or escalate")
    if tier_p < tier_threshold:
        return Route(agent, "strong", "uncertain model tier; use stronger model")
    return Route(agent, tier, "accepted Jev decisions")
