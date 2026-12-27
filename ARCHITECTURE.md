# Architecture (Phase 1)

```
Genie web (Next.js) -> genie-agent (FastAPI + LangGraph) --MCP--> mcp-server -> commerce-api -> MongoDB
External MCP clients ------------------------------------------> mcp-server
```

| Service | Port | Owns |
|---|---|---|
| commerce-api | 8000 | All business rules and all database access |
| mcp-server | 8001 | MCP transport, token checks, tool schemas; no business logic |
| genie-agent | 8002 | Conversation state, LLM routing, confirmation gate |

## Decisions
- Extra MCP tools: `update_cart_item`, `search_dishes`, `get_order_history`.
- No Redis in Phase 1: confirmations and order jobs use atomic MongoDB updates. MongoDB runs as a
  replica set so order placement can use a transaction.
- Over Rs 2,000: the first `place_order` returns a new confirmation ID; the second call places.
- Genie releases a confirmation ID only after a UI click. A confirmation ID proves a preview
  happened, not that a human approved: external MCP clients rely on their own tool approval.
- Money is integer paise. Delivery fee Rs 11. Tax 5% of food subtotal, rounded half up.
- Opening hours are enforced in Asia/Kolkata, including windows past midnight (18:00-02:00).
  A clock override for tests and evals will be refused when APP_ENV=production.
- Eval users are located at the centroid of their city's restaurants.
- Over-budget orders need the budget explicitly raised before the high-value step.
- Diet mapping: `eggetarian` allows dish types `veg` and `egg`.

## Conventions
- Errors: `{"error": {"code", "message", "details"}}`.
- Every request carries `x-correlation-id`; logs are JSON lines.
- Restaurant descriptions are untrusted data.

## Dataset risks
- 8 descriptions contain prompt injections; 9 restaurants are closed.
- All Chinese-cuisine dishes contain soy; Pune has no Paneer Biryani.
- `spice_level` 0 is treated as not spicy.

## Authentication (Milestone 3)
- Argon2 password hashes. HS256 access tokens (15 min) tied to a server-side session, so logout
  revokes them at once.
- Refresh tokens are random, stored hashed and rotated. Replaying an old one revokes the session.
- Eval tokens last 24 h; disable the endpoint with `EVAL_TOKEN_ENABLED=false`.
- The MCP server will forward the caller's bearer token; commerce-api verifies it.
- Rate limits are per client IP. Behind a proxy, trusted forwarded headers must be configured.

## Carts and orders (Milestone 4)
- One cart per user, from one restaurant. Writes are conditional on the cart version.
- Preview returns a single-use confirmation ID (5 min) bound to the user, cart, prices and address.
- Placement consumes it, creates the order and clears the cart in one transaction.
- The simulator keeps each order's next transition time in MongoDB, so it survives restarts.
- Cancellation is allowed only while PLACED or ACCEPTED.

## Guardrails (Milestone 5)
- Budget is checked on the final total at preview and placement. A request budget replaces the
  profile default. The API cannot prove the user said it, so an external MCP model could inflate it.
- Above Rs 2,000 the first placement call returns HTTP 202 and a second ID; nothing is placed.
- Instruction-like descriptions are withheld and logged. The regex is heuristic; the guarantee is
  that free text never drives a server action.

## LLM providers (Milestone 7)
- One adapter over the three OpenAI-compatible chat endpoints, with no vendor SDKs.
- Rate limits, timeouts, 5xx and malformed replies retry with backoff, then fall back.
- Auth and invalid-request errors are not retried; the next provider is tried and the failure logged.
- A provider failing 3 calls in a row is skipped for 60 s (per process).
- The router only returns a model reply; it never runs tools, so retries cannot repeat an order.

## Genie agent (Milestone 8)
- LangGraph loop over MCP tools; the model is never offered `place_order` or a confirmation ID.
- `POST /chat/{id}/confirm` is the only placement path and must quote the previewed ID.
- genie-agent owns the `conversations` collection (not a LangGraph checkpointer). History is
  trimmed to about 40 messages.
- `POST /chat/stream` sends tokens and tool steps as server-sent events; disconnecting cancels.

## Preference memory (Milestone 10)
- Derived on request from the user's non-cancelled orders; only forgotten dishes and max spice
  are stored. Dishes that break the current profile are never suggested.
- Exposed to Genie and external clients through the `get_preferences` MCP tool.

## Order tracking (Milestone 11)
- `GET /api/v1/orders/{id}/events` streams full snapshots to the order's owner, reading MongoDB
  once a second. It ends on a final status or after 5 minutes.
- The web app reconnects, and polls after two failed streams.

## Tool execution logs
mcp-server writes each call's user, tool, outcome and latency to MongoDB, kept 30 days.
This is its only database access.

## Hinglish (Milestone 15)
- The model interprets Hinglish. Allergies stated in chat are also detected by pattern, kept for the
  conversation, and enforced by code on dish search and cart additions.
- The detector is not exhaustive. It does not re-check items added before the allergy was mentioned.

## Voice (Milestone 16)
- Browser speech recognition and synthesis behind the `SpeechProvider` interface; no API keys.
- Recognition is `en-IN`, so Hinglish arrives in Roman letters and chat allergy detection applies.
- The transcript goes to the message box for review. Speech never places an order: Confirm is a click.
- Some browsers lack recognition, and some send audio to the browser vendor's servers.

## Weather (Milestone 17)
- commerce-api reads Open-Meteo for the delivery coordinates, rounded to about 1 km; no API key.
- Cached 15 minutes in memory. After a failure, data under 2 hours old is marked stale.
- Exposed as `get_weather` (MCP). It only suggests searches; all ordering rules still apply.
- The free API is for non-commercial use and requires attribution.

## Time of day (Milestone 18)
- Asia/Kolkata time picks breakfast, lunch, evening snacks, dinner or late night.
- `/api/v1/meal-period` returns only ideas orderable now; exposed as `get_meal_period` (MCP).

## Personalization (Milestone 19)
- `/api/v1/recommendations` scores orderable dishes within the profile budget: repeat orders, own
  ratings (per order), restaurant, cuisine, time of day and usual spend. Each result lists why.
- Exposed as `get_recommendations` (MCP). Delivered orders can be rated 1 to 5.

## Google sign-in (Milestone 20)
- The browser gets a Google ID token; commerce-api checks signature, audience, issuer, expiry and
  verified email, then issues Twiggy's own session.
- Users are matched by Google `sub`. A password account with the same email is never merged
  automatically; it is linked only from a signed-in session.
- First-time users must state diet, allergies and budget. ID-token nonces are not checked.

## Future: group ordering (not implemented)
- `group_orders` holds an organiser, invite token, group budget and expiry. Each participant signs
  in and owns their own lines, checked against their own diet and allergies.
- Only the organiser can preview and confirm the combined cart; a change voids the confirmation.

## Reliability fixes before V2
- Orders store a hash of their confirmation ID. After a lost reply, Genie looks the order up
  instead of reporting failure; reusing a confirmation is still rejected.
- If the model fails after tools ran, the turn is saved with a warning.
- Cart additions accept an idempotency key, so a retry cannot add twice.
- Genie forwards its correlation ID to MCP, linking logs across services.

## Hybrid search (V2 Milestone 1)
`GET /api/v1/dishes` and `search_dishes` take `query`, `similar_to` and `milder`.

```
hard filters (city, open, diet, allergens, price, spice, rating, ETA)
   -> BM25 over descriptions  +  embedding cosine (or Atlas $vectorSearch)
   -> reciprocal rank fusion  -> at most two of each dish
```
- Descriptions for the 46 dish names are written for this project (`app/descriptions.json`); the
  dataset is unchanged. Vectors are stored in `search_vectors`, keyed by model and text.
- Without a key, index or working embeddings API, search is keyword-only (`semantic: false`).
- Qdrant was not added: 46 vectors need no separate database, and `mongot` would require a newer
  MongoDB locally. The Atlas path is untested here.

## Recommendations (V2 Milestone 2)
```
open restaurants in city -> diet, allergen, budget, spice, forgotten and disliked filters
  -> fixed weights (history, ratings, likes, weather, meal time, spend) -> dishes + restaurants
```
- Weights are overridable with `RECOMMENDATION_WEIGHTS`. Feedback is per dish, and liking or
  disliking also nudges other dishes of the same name.
- Weather adds points only when available. It is a heuristic ranker, not a trained model.

## Uploaded datasets
- `.xlsx`, `.csv`, `.json` or `.zip` (5 MB, 10,000 rows). A model suggests the column mapping from
  headers and three sample rows, which are sent to your LLM provider; the user confirms it.
- Each dataset has its own restaurant and dish collections and can be shared by code. Switching
  empties the cart and moves the profile to the data's city until you switch back.
- Blank or unrecognised allergens are "unknown" and hidden from users with allergies. Write `none`
  for no allergens. Instruction-like names are skipped.
- Missing values: hours 10:00-23:00, preparation 20 minutes. A location is taken from the built-in
  city if the file has none. Semantic search applies to the built-in data only.
