# Twiggy + Genie

Food ordering through AI agents: a Commerce API, an MCP server, and Genie, a conversational web app.
Business and safety rules are enforced in code, and only a user's confirmation places a Genie order.

**Status:** tests pass locally and all three providers answer live. A full Groq run, external
MCP clients and deployment are not yet verified. See [acceptance](docs/acceptance.md).

**Stack:** FastAPI, MongoDB, official MCP SDK, LangGraph, OpenAI/Gemini/Groq, Next.js, Docker.

## Run locally (Windows PowerShell; needs Docker Desktop, Python 3.12, Node 20.9+)
```powershell
copy .env.example .env      # then set JWT_SECRET (32+ characters) and any LLM keys and models
docker compose up -d --build --wait
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python scripts/seed.py
cd apps/genie-web; npm install; npm run dev
```
Web app: http://localhost:3000. API docs: http://localhost:8000/docs (commerce), :8002/docs (Genie).

## More
- [Architecture](ARCHITECTURE.md), [API](docs/api.md), [MCP clients](docs/mcp-clients.md)
- [Evaluation](evaluations/README.md), [test report](docs/test-report.md)
- [Deployment](docs/deployment.md), [contributing](CONTRIBUTING.md)

## Evaluation results
Runs of 24 December 2026, made before the time-limit and follow-up fixes. No safety violations.

| Model | Intents | Passed | Median / p95 latency |
|---|---:|---:|---|
| gemini-3.5-flash-lite | 40 | 33 | 8.5 s / 15.0 s |
| gpt-6-luna | 10 | 9 (8 after review) | 4.6 s / 18.1 s |

One OpenAI "pass" added a 49-minute dish to a 30-minute request; the judge now checks this.
Five Gemini failures ask for dishes or prices the dataset does not offer in that city.
Cost is not reported: `evaluations/pricing.json` has no prices yet. Groq has no complete run.

## Known limitations
- Commerce simulator: no real restaurants, payments or delivery.
- An external MCP client's model can preview and place without a human; rely on its tool approval.
- Injection detection is pattern-based. Allergen data does not cover cross-contact.
- Web address changes use the city centre as the delivery point; there is no map picker.
