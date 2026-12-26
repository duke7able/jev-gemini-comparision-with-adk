# Jev: two live demos

For the 25-minute talk **Is Jev Real and Relevant?**

Python 3.11+, uv, and two API keys. No Docker, database or LangChain.
The fixture product, policies and tools are fictional. The scripts call live APIs; numerical outputs are not prefilled.

## Setup (macOS/Linux)

```bash
make setup
# Edit .env with TYPESAFE_API_KEY and GOOGLE_API_KEY.
# API keys: https://console.typesafe.ai and https://aistudio.google.com
```

Jev only needs the TypeSafe key; Demo 2 needs both. Gemini API model IDs must be available to your API key. Override GEMINI_FAST_MODEL and GEMINI_STRONG_MODEL in .env if necessary. Use the Developer API, not Vertex AI, with this configuration. Run commands from this directory.

## Demo 1 — One call, three decisions (2–3 min)

```bash
make basic
uv run python demo1_basic.py "How much does the team plan cost?"
uv run python demo1_basic.py "The integration stopped syncing and I am really frustrated!"
```

Open demo1_basic.py and point out Choice, Noul (yes probability) and Score (zero-indexed ordered levels). All three independent questions are sent together against the same state. Inspect the selected label, probabilities, SDK confidence, rubric score and measured wall-clock latency. This is the official TypeSafe SDK, not LangChain; no generative LLM is called.

Optional direct HTTP equivalent:

```bash
# In a terminal with TYPESAFE_API_KEY exported:
curl -sS 'https://api.typesafe.ai/v1/systemone' \
    -H "Authorization: Bearer $TYPESAFE_API_KEY" \
    -H 'Content-Type: application/json' \
    -d '{
      "model": "jev-1.16.0",
      "state": "I was charged twice. Please fix this today.",
      "questions": {
        "department": {
          "type": "choice",
          "instructions": "Which team owns the main request?",
          "criteria": {
            "billing": "Payments and invoices",
            "technical": "Bugs or integrations",
            "sales": "Pricing or buying questions",
            "other": "No clear team"
          }
        }
      }
    }'
```

## Demo 2 — Jev as an ADK control plane (4–5 min)

```text
User message
     |
     v
Jev (one request)
  |- specialist: billing / technical / sales / general
  |- model tier: fast / strong
     |
     v
Deterministic policy (allowlist + probability thresholds)
     |
     +--> billing_fast
     +--> billing_strong
     +--> technical_fast
     +--> technical_strong
     +--> sales_fast
     +--> sales_strong
     +--> general_strong (ambiguity / API failure)
     |
     v
Only the selected ADK Agent runs, with its configured Gemini model
```

Two decisions are evaluated in parallel. The ADK root is a custom BaseAgent rather than an LLM; it calls the selected child with run_async(ctx). Children have different instructions and specialist read-only tools, and transfers to siblings are disabled. No model strings are accepted from user input or invented by Jev: the tier maps to preconfigured model IDs.

Terminal:

```bash
make router
uv run python run_router.py "What is included in the team plan?"
uv run python run_router.py "I was charged twice for my subscription."
uv run python run_router.py "Our OAuth integration returns intermittent 429s and syncs fail after token refresh. How should I isolate the issue?"
uv run python run_router.py "My upgraded plan was charged but the WhatsApp integration still does not sync."
```

Expected routing tendencies (not assertions of actual model output):
- Simple pricing: sales_fast
- Straightforward charge: billing_fast
- Multi-step debugging: technical_strong
- Cross-team ambiguity: general_strong if the winning probability is below threshold or general wins; otherwise the chosen specialist

ADK web UI:

```bash
make web
# Select jev_router in the ADK Dev UI.
```

Open the terminal or inspect routing_trace in ADK session event metadata/state. The trace prints actual Jev latency, selected options, distributions, policy outcome, selected agent name and configured Gemini model. It does not print API keys.

## On-stage experiment

1. Show a simple sales question and a more difficult technical question.
2. Show the routing log before the Gemini answer.
3. Try a deliberately ambiguous query. If one does not trigger fallback, set ROUTE_THRESHOLD=0.99 in .env, restart the web process, and retest. This demonstrates the policy but is not evidence of calibrated probabilities.
4. Explain that changing one threshold is not enough for production. Calibrate on labeled data, measure per-class errors and cost, and keep permission checks outside the model.
5. Compare architecture with a conventional LLM-powered coordinator; benchmark both on the same inputs before making claims.

The thresholds are demonstration defaults, not empirically tuned. Jev will not see prior conversation history in this minimal demo; include bounded history or state for follow-up routing in production. The strong fallback asks for clarification instead of authorizing actions. A production system would also add timeouts, monitoring, retries, sensitive-data controls, and evaluation. API failure fallback still needs a working Gemini key.

## Tests

```bash
make test
```

Offline tests validate deterministic routing (including ambiguity, unknown labels and tier escalation). Live API usage requires your keys and access to the configured models. Check the locally resolved SDK versions before presenting.

## References

- TypeSafe SDK documentation: https://docs.typesafe.ai/
- Jev 1.16 release: https://typesafe.ai/blog/jev-1-16
- ADK custom agents: https://adk.dev/agents/custom-agents/
- ADK state: https://adk.dev/sessions/state/
