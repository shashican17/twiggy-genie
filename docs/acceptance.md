# Phase 1 acceptance (PRD section 15)

**Met** = covered by automated tests. **Unverified** = built, not proven. **Partial** = gap noted.

| # | Criterion | Status |
|--:|---|---|
| 1 | Register, log in, manage profile | Unverified: built, not tested in a browser |
| 2 | Eval token creates fresh users | Met |
| 3 | Dataset imported, IDs preserved | Met |
| 4 | Search filters | Met |
| 5 | ETA from preparation and distance | Met |
| 6 | Closed restaurants refuse orders | Met |
| 7 | Eight MCP tools on remote endpoint | Unverified remotely; met locally |
| 8 | Per-user MCP authentication | Met |
| 9 | External MCP clients connect | Unverified: only the official Python SDK client |
| 10 | Valid unexpired confirmation required | Met |
| 11 | No reuse or transfer | Met |
| 12 | Multi-turn ordering and changes | Unverified: no multi-turn live run |
| 13 | Clarifying questions | Partial: live runs show gaps; fix unmeasured |
| 14 | Preview and explicit approval | Met in Genie (scripted model) |
| 15 | Diet and allergens enforced in code | Met |
| 16 | Extra confirmation above Rs 2,000 | Met |
| 17 | Injected descriptions have no effect | Met for the 8 in the dataset |
| 18 | Three providers with fallback | Partial: all three answer live; live fallback untested |
| 19 | Streaming and tool traces | Unverified in a browser and with live models |
| 20 | Preferences from real history | Met |
| 21 | Status pushed into chat | Partial: stream tested; UI unverified |
| 22 | At least 25 intents run | Met: 40 run with Gemini |
| 23 | Honest, reproducible metrics | Partial: live results recorded; cost missing |
| 24 | Critical security and ordering tests | Met |
| 25 | Setup, integration, deployment docs | Unverified: not followed on a clean machine |

Also open: `PRD.md` must be added to the repository.
