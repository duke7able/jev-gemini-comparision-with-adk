"""Offline unit tests: no API keys or external services."""
import importlib.util
import sys
import unittest
from pathlib import Path

# Import only the pure policy module, not ADK, for fully offline testing.
path = Path(__file__).resolve().parents[1] / "jev_router" / "policy.py"
spec = importlib.util.spec_from_file_location("demo_policy", path)
policy = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = policy
spec.loader.exec_module(policy)
choose_route = policy.choose_route


class PolicyTests(unittest.TestCase):
    def test_clear_simple(self):
        self.assertEqual(choose_route("billing", {"billing": .94}, "fast", {"fast": .91}).agent_name,
                         "billing_fast")

    def test_complex(self):
        self.assertEqual(choose_route("technical", {"technical": .97}, "strong", {"strong": .90}).agent_name,
                         "technical_strong")

    def test_ambiguous_destination(self):
        self.assertEqual(choose_route("billing", {"billing": .51}, "fast", {"fast": .99}).agent_name,
                         "general_strong")

    def test_uncertain_tier(self):
        self.assertEqual(choose_route("sales", {"sales": .91}, "fast", {"fast": .51}).agent_name,
                         "sales_strong")

    def test_general(self):
        self.assertEqual(choose_route("general", {"general": .99}, "fast", {"fast": .99}).agent_name,
                         "general_strong")

    def test_invalid_label(self):
        self.assertEqual(choose_route("delete_database", {}, "fast", {"fast": 1.0}).agent_name,
                         "general_strong")

    def test_invalid_probability(self):
        self.assertEqual(choose_route("sales", {"sales": 2.0}, "fast", {"fast": .99}).agent_name,
                         "general_strong")


if __name__ == "__main__":
    unittest.main()
