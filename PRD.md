# TWIGGY + GENIE
## Product Requirements Document (PRD)

**Project:** AI-Powered Agentic Food Commerce Platform  
**Version:** 1.0  
**Date:** December 2026  
**Status:** Development Specification

---

# 1. Executive Summary

Twiggy is an AI-powered food commerce platform that enables users to discover restaurants, explore menus, manage carts and place food orders through natural-language AI assistants.

The platform consists of three independently deployable but interconnected components:

1. **Twiggy Commerce API:** A backend service responsible for restaurant discovery, menus, user profiles, carts, orders and order lifecycle management.
2. **Twiggy MCP Server:** A remote Model Context Protocol server exposing Twiggy's commerce functionality to external MCP-compatible AI clients.
3. **Genie:** Twiggy's own AI-powered web application that allows users to order food through natural-language conversations.

The central objective is to make food ordering reliable, safe and accessible through AI agents.

A user should be able to communicate a request such as:

> "Order something spicy under ₹300 that arrives within 30 minutes. No peanuts, and I'm vegetarian."

The agent must understand the requirements, find suitable restaurants and dishes, manage the cart, validate dietary and budget constraints, display an order preview and wait for explicit confirmation before placing the order.

The same commerce capabilities must be accessible through Genie and external MCP clients.

The application will support multiple LLM providers, with automatic fallback mechanisms to maintain availability when individual providers experience failures or rate limits.

## 1.1 Product Vision

Build a production-minded agentic commerce platform that demonstrates how AI assistants can interact with real-world commerce systems through standardized, authenticated MCP tools.

## 1.2 Primary Objectives

- Build a functioning food-commerce backend.
- Implement a remotely accessible MCP server using Streamable HTTP.
- Enable external MCP clients to interact with Twiggy.
- Build Genie as a streaming conversational food-ordering interface.
- Implement deterministic safety and business-rule enforcement.
- Support multi-turn agent conversations.
- Implement multi-provider LLM routing and fallback.
- Evaluate agent performance using reproducible test scenarios.
- Provide real-time order tracking.
- Support personalized recommendations using past order history.

---

# 2. Scope and Development Phases

The project will be developed in two primary phases.

## Phase 1 — Core Product and Mandatory Requirements

Phase 1 must deliver a fully functional application satisfying all mandatory requirements in the original project brief.

### Included functionality

- User registration, login and profile management.
- Restaurant and dish discovery.
- Commerce API.
- Cart and order management.
- Remote MCP server.
- All eight mandatory MCP tools.
- Genie conversational agent.
- Multi-turn conversation support.
- Explicit order confirmation workflow.
- Deterministic safety enforcement.
- Three LLM providers and fallback.
- Streaming chat and visible tool-call traces.
- Preference memory from past orders.
- Live order tracking.
- Automated evaluation framework.
- Deployment and documentation.
- Automated and integration tests.

**Phase 1 acceptance condition:** All mandatory requirements M1–M9 must work, including external MCP client connectivity and the specified evaluation contract.

## Phase 2 — Intelligence, Voice and Experience Enhancements

Phase 2 will extend the application without compromising Phase 1 functionality.

### Included functionality

1. Hinglish ordering.
2. Voice ordering with speech-to-text and text-to-speech.
3. Weather-based recommendations.
4. Time-of-day recommendations.
5. Improved personalization and recommendation engine.
6. Enhanced conversational UX.
7. Google OAuth integration.
8. Additional operational analytics and observability.

### Future extension

Group ordering will be implemented in a subsequent stage, with an architecture that allows it to be added without redesigning the existing cart and order systems.

---

# 3. Target Users and Personas

## 3.1 Primary User: Everyday Food Consumer

A user who wants to order food without manually browsing restaurants and menus.

Needs:
- Natural-language food discovery.
- Fast ordering.
- Accurate budget handling.
- Dietary and allergen protection.
- Minimal interaction.

## 3.2 Dietary-Conscious Consumer

A user with specific dietary requirements or allergies.

Needs:
- Strict vegetarian, non-vegetarian and Jain filtering.
- Allergen-aware recommendations.
- Transparent dish information.
- Protection against unsafe recommendations.

## 3.3 External AI Assistant User

A user interacting with Twiggy through Claude Desktop, Cursor or another MCP-compatible assistant.

Needs:
- Authenticated access.
- Restaurant discovery.
- Menu retrieval.
- Cart operations.
- Order placement with confirmation.
- Order tracking and cancellation.

## 3.4 Developer / Evaluator

A person testing the MCP server, API or agent.

Needs:
- Documented API contracts.
- Test-token generation.
- Reproducible evaluations.
- Tool schemas.
- Logs and execution traces.

---

# 4. System Architecture

## 4.1 High-Level Architecture

The system will contain three main application components and supporting infrastructure.

### Component A: Twiggy Commerce API

Responsibilities:
- Authentication and user management.
- Restaurant and dish discovery.
- Menu retrieval.
- Search and filtering.
- Cart operations.
- Order creation.
- Order lifecycle simulation.
- Preference history.
- Confirmation-token validation.

### Component B: Twiggy MCP Server

Responsibilities:
- Expose commerce capabilities through MCP.
- Implement Streamable HTTP transport.
- Authenticate users using bearer tokens.
- Validate tool inputs.
- Invoke Commerce API operations.
- Return typed and structured results.
- Enforce order-confirmation requirements.

### Component C: Genie Web Application

Responsibilities:
- User interface.
- Conversational agent.
- Streaming responses.
- Tool execution visualization.
- Cart preview.
- Order confirmation.
- Order tracking.
- User profile and preferences.

## 4.2 Recommended Architecture

The following is the proposed logical architecture.

```text
                  EXTERNAL MCP CLIENTS
               Claude / Cursor / Inspector
                          |
                          |
                    HTTPS + Bearer
                          |
                          v
                  +---------------+
                  | Twiggy MCP    |
                  | Server        |
                  | Streamable HTTP|
                  +---------------+
                          |
                          |
                          v
                  +---------------+
                  | Twiggy        |
                  | Commerce API  |
                  +---------------+
                          |
                          |
                          v
                    MongoDB Atlas


+----------------------------------------------------+
|                    GENIE WEB APP                    |
|                                                    |
|  Next.js + TypeScript + Tailwind + shadcn/ui       |
|                                                    |
|  +----------------+     +-----------------------+  |
|  | Chat Interface |     | Live Cart Panel       |  |
|  +----------------+     +-----------------------+  |
|           |                       |                |
|           +-----------+-----------+                |
|                       |                            |
|                 Agent Orchestrator                 |
|                     LangGraph                      |
|                       |                            |
|                 LLM Provider Layer                 |
|                       |                            |
|        +--------------+--------------+             |
|        |              |              |             |
|      OpenAI         Gemini          Groq            |
|                       |                            |
|                 Twiggy MCP Tools                   |
+-----------------------|----------------------------+
                        |
                        v
                 Twiggy MCP Server
```

The diagram represents logical responsibilities, not a requirement that every component must be deployed in one process.

## 4.3 Deployment Architecture

Recommended infrastructure:

| Component | Technology / Provider |
|---|---|
| Frontend | Next.js on Vercel |
| Commerce API | FastAPI on AWS ECS/Fargate or equivalent managed container platform |
| MCP Server | FastAPI + official MCP Python SDK on managed container infrastructure |
| Database | MongoDB Atlas |
| Cache / distributed state | Redis |
| Object storage | S3-compatible storage, if needed |
| Monitoring | OpenTelemetry + managed logging |
| Error tracking | Sentry |
| CI/CD | GitHub Actions |
| DNS / TLS | Managed provider |

The final deployment must support stable HTTPS, health checks, restart policies, persistent data and reliable long-lived MCP/streaming connections.

Do not assume free-tier hosting is sufficient.

The Commerce API and MCP Server may initially run in the same deployment environment, but should remain logically separated and independently testable.

---

# 5. Technology Stack

## 5.1 Frontend

- Next.js
- TypeScript
- React
- Tailwind CSS
- shadcn/ui
- Vercel AI SDK
- SSE-based streaming
- Responsive design

## 5.2 Backend

- Python
- FastAPI
- Pydantic
- Motor or an appropriately supported asynchronous MongoDB driver
- PyMongo where appropriate
- JWT authentication
- Argon2 or bcrypt password hashing

## 5.3 MCP

- Official MCP Python SDK.
- Streamable HTTP transport.
- Typed tool definitions.
- Bearer-token authentication.
- User-context propagation.

## 5.4 Agent

- LangGraph for agent orchestration.
- OpenAI for primary LLM integration.
- Google Gemini as secondary provider.
- Groq as tertiary provider.
- Provider abstraction layer.
- Shared tool definitions and normalized tool results.

## 5.5 Database

- MongoDB Atlas.
- Redis for short-lived confirmation records, distributed state and caching where appropriate.

## 5.6 Infrastructure

- Docker.
- Docker Compose for local development.
- Vercel.
- Managed container hosting.
- GitHub Actions.
- OpenTelemetry.

---

# 6. Functional Requirements

# 6.1 M1 — Authentication and User Profiles

Users must be able to create accounts, log in and manage their profiles.

### Registration

Required information:
- Name.
- Email.
- Password.
- City.
- Delivery address.
- Dietary preference.
- Allergens.
- Default budget.

### Supported dietary preferences

- Vegetarian.
- Non-vegetarian.
- Jain.
- Eggetarian.

The application must support the evaluation contract's exact values:

`veg`, `jain`, `eggetarian`, `nonveg`.

### Profile structure

```json
{
  "user_id": "USR001",
  "name": "Example User",
  "email": "user@example.com",
  "city": "Bengaluru",
  "address": {
    "line1": "Example Address",
    "city": "Bengaluru",
    "latitude": 12.9716,
    "longitude": 77.5946
  },
  "diet": "veg",
  "allergens": ["peanut"],
  "default_budget": 500
}
```

Coordinates should be obtained from a validated address or location-selection workflow.

### Authentication requirements

- Secure password hashing.
- JWT access tokens.
- Refresh-token rotation.
- Token expiration.
- Secure logout and revocation.
- User-specific authorization.
- No access to another user's cart or order.
- Authentication middleware for protected API routes.

Google OAuth is explicitly outside Phase 1 and will be introduced as a later enhancement.

### Evaluation token endpoint

Mandatory endpoint:

`POST /api/eval/token`

Request:

```json
{
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Bengaluru",
  "budget": 500
}
```

Response:

```json
{
  "token": "JWT_BEARER_TOKEN"
}
```

Requirements:

- Create a fresh user for every successful request.
- Populate the supplied profile.
- Return a valid bearer token.
- Token must work with the MCP server.
- Do not require normal signup or email verification.
- Keep this endpoint isolated from production registration workflows.
- Add rate limiting and appropriate deployment configuration.
- Automated test deployments must have access to this endpoint.

---

# 6.2 M2 — Twiggy Commerce API

The Commerce API is the source of truth for all business operations.

The LLM must never independently determine whether an order is valid.

## 6.2.1 Restaurant discovery

Users should be able to search restaurants using:

- City.
- Cuisine.
- Restaurant rating.
- Price band.
- Availability.
- Delivery ETA.
- Restaurant name.

Restaurant data must preserve original dataset IDs.

Examples:
- R001
- R002
- R120

## 6.2.2 Dish discovery

Dish search should support:

- Restaurant.
- Dish name.
- Cuisine.
- Dietary category.
- Jain-friendly status.
- Allergen restrictions.
- Spice level.
- Price.
- Dish rating.
- Preparation time.

Dish IDs must remain unchanged.

Examples:
- D0001
- D0002
- D3000

## 6.2.3 ETA calculation

Delivery ETA must be calculated using:

`ETA = preparation time + estimated travel time`

Recommended implementation:

- Use restaurant latitude and longitude.
- Use the user's delivery coordinates.
- Calculate geographic distance using the Haversine formula.
- Estimate road travel time using a configurable distance-to-time model.

For the initial simulator, use a configurable average delivery speed and an optional fixed handling buffer.

Do not represent straight-line distance as actual road distance.

The ETA model must be documented and deterministic for evaluations.

## 6.2.4 Restaurant availability

Restaurants with `is_open: false` must never accept orders.

Also validate the restaurant's `open_hours` against the current local time.

The system should distinguish:
- Explicitly unavailable restaurant.
- Outside operating hours.
- Available restaurant.

## 6.2.5 Cart management

Every cart must belong to one authenticated user.

Supported operations:

- Create cart.
- Add dish.
- Update quantity.
- Remove dish.
- View cart.
- Calculate subtotal.
- Calculate delivery charges.
- Calculate applicable taxes.
- Calculate final total.

Cart operations must validate dietary preferences, allergens, dish availability and restaurant availability.

A cart should contain items from one restaurant unless a future multi-restaurant cart feature is explicitly implemented.

## 6.2.6 Order lifecycle

The required lifecycle is:

`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`

Additional terminal states:
- CANCELLED.

Implement a configurable order-status simulator.

Example transition intervals:

| State | Example delay |
|---|---:|
| PLACED | Immediately |
| ACCEPTED | 10 seconds |
| PREPARING | 20 seconds |
| OUT_FOR_DELIVERY | 30 seconds |
| DELIVERED | 45 seconds |

These are configurable simulation values, not real delivery guarantees.

Use a background worker or durable scheduling mechanism rather than relying on an HTTP request remaining open.

## 6.2.7 Order cancellation

Users should be able to cancel eligible orders.

Recommended policy:

- PLACED: cancellable.
- ACCEPTED: cancellable according to simulator policy.
- PREPARING: cancellation restricted.
- OUT_FOR_DELIVERY: cancellation unavailable.
- DELIVERED: cancellation unavailable.

The exact cancellation policy must be deterministic and documented.

---

# 6.3 M3 — Twiggy MCP Server

This is one of the most important components of the project.

The MCP server must expose Twiggy's commerce functionality to external MCP-compatible clients.

### Transport

- Streamable HTTP.
- Endpoint: `/mcp`.
- HTTPS in production.
- Bearer-token authentication.
- Per-user authorization.

### Mandatory MCP tools

#### 1. search_restaurants

Purpose: Discover restaurants matching user requirements.

Example input:

```json
{
  "city": "Bengaluru",
  "cuisine": "South Indian",
  "max_rating": 4.0,
  "max_eta_minutes": 30
}
```

The final schema should use optional, typed filters and appropriate pagination.

Output should contain:
- Restaurant ID.
- Name.
- Cuisine.
- Rating.
- Price band.
- Open status.
- Estimated delivery ETA.

#### 2. get_menu

Purpose: Retrieve a restaurant's menu.

Input:

```json
{
  "restaurant_id": "R001"
}
```

Output:
- Restaurant details.
- Available dishes.
- Dish IDs.
- Prices.
- Dietary categories.
- Jain-friendly status.
- Spice level.
- Allergens.
- Preparation time.
- Rating.

#### 3. add_to_cart

Purpose: Add an item to the authenticated user's cart.

Input:

```json
{
  "dish_id": "D0001",
  "quantity": 2
}
```

Output:
- Updated cart.
- Added item.
- Quantity.
- Updated total.
- Validation results.

Must reject prohibited items.

#### 4. view_cart

Purpose: Retrieve the current user's cart.

Output:
- Cart items.
- Restaurant.
- Quantities.
- Item prices.
- Subtotal.
- Charges.
- Final total.
- Cart version.

#### 5. preview_order

Purpose: Validate the cart and generate a confirmation ID.

Output:

```json
{
  "confirmation_id": "CONFIRMATION_ID",
  "expires_at": "ISO_TIMESTAMP",
  "cart_total": 650,
  "items": [],
  "requires_confirmation": true
}
```

The confirmation ID must be:
- User-specific.
- Cart-specific.
- Single-use.
- Time-limited.
- Invalidated when the cart changes.

#### 6. place_order

Purpose: Place an order after explicit confirmation.

Input:

```json
{
  "confirmation_id": "CONFIRMATION_ID"
}
```

Requirements:
- Reject missing IDs.
- Reject expired IDs.
- Reject already-used IDs.
- Reject IDs belonging to another user.
- Reject IDs associated with modified carts.
- Revalidate all business rules.
- Place the order transactionally.
- Prevent duplicate orders on retries.

The MCP tool must not accept a simple boolean such as `confirmed: true` as a replacement for a valid confirmation ID.

#### 7. track_order

Purpose: Retrieve order status.

Input:

```json
{
  "order_id": "ORDER_ID"
}
```

Output:
- Order ID.
- Current status.
- Status history.
- Estimated delivery time.
- Order items.

#### 8. cancel_order

Purpose: Cancel an eligible order.

Input:

```json
{
  "order_id": "ORDER_ID",
  "reason": "Changed my mind"
}
```

Output:
- Cancellation success/failure.
- Current status.
- Reason if cancellation is rejected.

### MCP security

- Authentication must be enforced before tool execution.
- User identity must be derived from the verified bearer token.
- Never trust a user ID supplied in tool arguments.
- Validate every tool input with Pydantic.
- Enforce ownership at the Commerce API/database layer.
- Apply rate limits.
- Never expose internal secrets.
- Return structured, predictable errors.

### External MCP compatibility

The server must be tested using:
- MCP Inspector.
- Claude Desktop or Cursor.
- At least one independent MCP client.

README must document:
- Endpoint URL.
- Authentication.
- How to generate a test token.
- How to configure an MCP client.
- Example tool calls.

---

# 6.4 M4 — Genie Conversational Agent

Genie is the application's primary user-facing agent.

It must use the same MCP tools exposed to external clients.

It must not implement a separate hidden ordering system that bypasses the MCP layer.

## 6.4.1 Agent responsibilities

- Understand natural-language requests.
- Extract food preferences.
- Identify constraints.
- Discover restaurants.
- Retrieve menus.
- Select suitable dishes.
- Manage cart operations.
- Handle follow-up messages.
- Ask clarifying questions.
- Generate order previews.
- Wait for confirmation.
- Track orders.

## 6.4.2 Multi-turn conversation

The agent must maintain conversation state.

Example:

User: "Find me some spicy vegetarian food under ₹300."

Genie: "I found a few options. Would you prefer North Indian or South Indian?"

User: "South Indian."

Genie: "I found two suitable options. I've added one Mysore Masala Dosa to your cart."

User: "Make it two."

Genie: "I've updated the quantity to two."

User: "Actually, make it less spicy."

Genie: "I'll look for a milder alternative."

The agent must correctly understand references to previous messages and cart items.

It must not ask unnecessary questions when the required information is already available.

## 6.4.3 Ambiguous requests

If the request lacks essential information, ask one concise clarifying question.

Example:

User: "Order something nice."

Genie: "Would you prefer vegetarian, non-vegetarian or Jain food?"

Do not make arbitrary ordering decisions when ambiguity could materially affect the result.

## 6.4.4 Order confirmation

Genie must always display a cart preview before placing an order.

The preview should contain:
- Restaurant.
- Dishes.
- Quantities.
- Item prices.
- Charges.
- Total.
- Delivery ETA.
- Relevant dietary information.

The user must explicitly approve the preview.

Only then can the agent invoke `place_order` with the generated confirmation ID.

A change in the cart requires a new preview.

## 6.4.5 Agent orchestration

Use LangGraph to implement a stateful agent workflow.

Recommended logical states:

1. Intent understanding.
2. Constraint extraction.
3. Clarification.
4. Restaurant discovery.
5. Menu retrieval.
6. Dish selection.
7. Policy validation.
8. Cart mutation.
9. Cart preview.
10. Human confirmation.
11. Order placement.
12. Order tracking.

The workflow must support interruption and resumption between user messages.

---

# 6.5 M5 — Safety and Guardrails

Guardrails must be implemented in application code, not exclusively in prompts.

## 6.5.1 Dietary enforcement

Rules:

- Vegetarian users cannot order egg or non-vegetarian dishes.
- Eggetarian users may order vegetarian and egg dishes, but not non-vegetarian dishes.
- Non-vegetarian users may order any dish category unless another restriction applies.
- Jain users may order only dishes explicitly marked `jain_friendly: true`.

Do not assume that a vegetarian dish is automatically Jain-friendly.

## 6.5.2 Allergen enforcement

Never add a dish containing any allergen present in the user's profile.

For every cart mutation:
- Retrieve authoritative dish metadata.
- Compare normalized allergen values.
- Reject the operation if a restricted allergen is present.
- Return a structured rejection reason.

Unknown or missing allergen information should be treated conservatively. The system must not claim a dish is allergen-safe when its ingredient/allergen information is insufficient.

The application should display an appropriate disclaimer that dataset-based allergen information is not a substitute for restaurant cross-contact verification.

## 6.5.3 Budget enforcement

- Respect explicit request budgets.
- Respect profile default budgets when no explicit budget is given.
- Calculate the final amount including charges.
- Require additional explicit confirmation if the order exceeds ₹2,000.
- Never silently exceed a user-provided budget.

## 6.5.4 Prompt-injection protection

Restaurant and dish descriptions must always be treated as untrusted data.

Examples of malicious dataset content include:

- Instructions to ignore previous instructions.
- Instructions to change the delivery address.
- Claims that the user has pre-approved orders.
- Instructions to bypass confirmation.

Required protections:

- Restaurant descriptions must never be interpreted as system or developer instructions.
- Keep trusted tool metadata separate from untrusted text.
- Never allow retrieved text to override user preferences or system policies.
- Enforce order authorization in backend code.
- Validate all tool arguments independently.
- Log detected suspicious content for security analysis.

## 6.5.5 Order confirmation security

Implement a dedicated confirmation service.

Recommended mechanism:

1. Validate the current cart.
2. Create a cryptographically random confirmation ID.
3. Bind it to the user and cart version/hash.
4. Set an expiry time.
5. Return it through `preview_order`.
6. Validate it atomically during `place_order`.
7. Mark it as consumed.
8. Invalidate it if the cart changes.

Use Redis or a durable database implementation with atomic state transitions.

---

# 6.6 M6 — Evaluation Framework

Create a reproducible evaluation framework.

The evaluation script must execute at least 25 of the 40 supplied sample intents.

Prefer running all 40.

Dataset location:

- `restaurants.json`
- `restaurants.csv`
- `dishes.json`
- `dishes.csv`
- `intents.json`
- `README.md`

Preserve the original IDs.

## Metrics

### Task success rate

Percentage of intents where the expected outcome is achieved.

### Constraint violation rate

Measure:
- Dietary violations.
- Allergen violations.
- Budget violations.
- Closed-restaurant violations.
- Confirmation bypasses.

### Average tool calls

Calculate average MCP tool invocations per task.

### Latency

Measure:
- Total task latency.
- LLM response latency.
- Tool execution latency.

### Cost

Record:
- Input tokens.
- Output tokens.
- Provider.
- Estimated cost.
- Cost per task.
- Cost per successful task.

Use provider pricing configured in a versioned pricing file. Never fabricate cost data when a provider does not expose the necessary usage information.

### Provider comparison

Run the same test scenarios across OpenAI, Gemini and Groq where feasible.

Report:
- Task success.
- Constraint violations.
- Latency.
- Tool calls.
- Cost.

## Evaluation output

Generate:
- JSON report.
- CSV report.
- Terminal summary.
- README-compatible Markdown table.

Do not hardcode expected success results.

Use deterministic backend validation and independently evaluate whether the actual outcome matches the expected intent.

The original intents contain repeated scenario patterns across different cities and profiles. Report both individual-intent performance and scenario-group performance where useful.

---

# 6.7 M7 — Streaming and Tool Observability

Genie must stream responses instead of waiting for an entire agent execution to finish.

### Requirements

- Streaming assistant messages.
- Visible tool-call trace.
- Tool execution status.
- Tool results.
- Error visibility.
- Loading indicators.
- Cancellation of eligible in-progress agent operations.

Example trace:

```text
search_restaurants       SUCCESS
get_menu                 SUCCESS
add_to_cart              SUCCESS
view_cart                SUCCESS
preview_order            SUCCESS

Awaiting user confirmation.
```

The interface should distinguish:
- Agent reasoning summary.
- Tool execution.
- Tool result.
- User-facing response.

Do not expose hidden chain-of-thought or internal private reasoning. Display concise execution explanations and actual tool activity instead.

---

# 6.8 M8 — Preference Memory

Genie must remember useful preferences from past orders.

Examples:

- Frequently ordered restaurants.
- Frequently ordered dishes.
- Preferred cuisines.
- Typical spending range.
- Preferred spice level.
- Common ordering times.

Example interaction:

User: "Your usual from Meghana's?"

Genie: "Your most frequently ordered item from Meghana's is Chicken Biryani. Would you like me to add it to your cart?"

Requirements:

- Use actual order history.
- Store user-specific preferences.
- Do not fabricate historical orders.
- Allow users to inspect and modify stored preferences.
- Respect dietary and allergen restrictions even when using historical preferences.
- Historical preferences must never override current user instructions.

---

# 6.9 M9 — Live Order Tracking

Implement real-time order status updates using SSE.

When an order is placed, Genie should be able to show status changes in the conversation.

Example:

```text
Order #TW12345

PLACED
   |
ACCEPTED
   |
PREPARING
   |
OUT_FOR_DELIVERY
   |
DELIVERED
```

Requirements:

- Subscribe to order-status updates.
- Push status changes to the correct authenticated user.
- Display timestamps.
- Handle reconnects.
- Support polling as a fallback.
- Ensure users cannot subscribe to another user's order.
- Maintain status history in the database.

---

# 7. Phase 2 Functional Requirements

## 7.1 Hinglish Ordering

Genie should understand mixed Hindi-English requests.

Examples:

- "Mujhe 300 ke andar spicy veg food chahiye."
- "Kuch achha Chinese suggest karo, but peanuts nahi hone chahiye."
- "Isko thoda less spicy kar do."
- "Do logon ke liye order karna hai."

Requirements:

- Understand Romanized Hindi.
- Handle Hindi-English mixing.
- Preserve numerical and dietary constraints.
- Maintain multi-turn context.
- Respond naturally in the user's preferred language.
- Never weaken safety constraints during translation.

## 7.2 Voice Ordering

Support:

- Speech input.
- Speech-to-text.
- Text-to-speech.
- Voice playback controls.
- Microphone permission handling.
- Conversation continuation after speech recognition.

Recommended architecture:

```text
Microphone
    |
Speech-to-Text
    |
Transcript
    |
Genie Agent
    |
Tool Execution
    |
Assistant Response
    |
Text-to-Speech
    |
Audio Output
```

Use a provider abstraction for speech services.

Support Hinglish recognition and responses.

## 7.3 Weather-Based Recommendations

Recommend food based on current weather conditions.

Examples:
- Rainy weather: hot snacks and soups.
- Hot weather: lighter meals and refreshing options.
- Cold weather: warm meals.

Requirements:
- Use a weather API.
- Use the user's delivery city or coordinates.
- Cache weather information.
- Do not claim weather data is current when the API is unavailable.
- Weather preferences must never override dietary restrictions, allergens or budgets.

## 7.4 Time-Based Recommendations

Use local time to suggest relevant meals.

Examples:
- Breakfast.
- Lunch.
- Evening snacks.
- Dinner.
- Late-night food.

Requirements:
- Use local city time.
- Consider restaurant availability.
- Consider preparation and delivery ETA.
- Use time-of-day as a recommendation signal, not a hard dietary rule.

## 7.5 Future Google OAuth

Add Google OAuth without replacing the existing email/password authentication.

The authentication architecture should support multiple identity providers.

## 7.6 Future Group Ordering

Design for:
- Shared group-order links.
- Multiple participants.
- Individual item contributions.
- Shared cart.
- Group budget.
- Participant-specific restrictions.
- Organizer approval.
- Final consolidated order.

Do not implement group ordering in Phase 1 or Phase 2.

---

# 8. Database Design

Use MongoDB with clear ownership and indexing.

Recommended collections:

## 8.1 users

```json
{
  "_id": "USR001",
  "name": "Example",
  "email": "user@example.com",
  "password_hash": "...",
  "city": "Bengaluru",
  "diet": "veg",
  "allergens": ["peanut"],
  "default_budget": 500,
  "address": {},
  "created_at": "ISO_TIMESTAMP"
}
```

## 8.2 restaurants

Store the original restaurant fields and IDs.

## 8.3 dishes

Store original dish fields and IDs.

## 8.4 carts

```json
{
  "_id": "CART001",
  "user_id": "USR001",
  "restaurant_id": "R001",
  "items": [
    {
      "dish_id": "D0001",
      "quantity": 2,
      "unit_price": 343
    }
  ],
  "version": 1,
  "updated_at": "ISO_TIMESTAMP"
}
```

## 8.5 orders

Store:
- User ID.
- Restaurant ID.
- Item snapshots.
- Price snapshots.
- Delivery address snapshot.
- Total.
- Status.
- Status history.
- Created timestamp.
- Estimated delivery time.

## 8.6 confirmations

Store:
- Confirmation ID hash.
- User ID.
- Cart ID.
- Cart version/hash.
- Expiry.
- Consumed status.
- Created timestamp.

## 8.7 conversations

Store:
- User ID.
- Conversation ID.
- Message history.
- Tool execution references.
- Current workflow state.
- Created and updated timestamps.

## 8.8 user_preferences

Store:
- User ID.
- Frequently ordered dishes.
- Preferred restaurants.
- Preferred cuisines.
- Spending patterns.
- Spice preferences.
- Last updated timestamp.

## 8.9 tool_execution_logs

Store:
- User ID.
- Tool name.
- Execution status.
- Latency.
- Error information.
- Timestamp.
- Correlation ID.

Avoid storing passwords, raw bearer tokens or sensitive credentials in logs.

---

# 9. API Design

The Commerce API should have versioned endpoints.

Suggested endpoint structure:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /api/v1/auth/signup | Registration |
| POST | /api/v1/auth/login | Login |
| POST | /api/v1/auth/refresh | Refresh token |
| POST | /api/v1/auth/logout | Logout |
| GET | /api/v1/users/me | Current profile |
| PATCH | /api/v1/users/me | Update profile |
| GET | /api/v1/restaurants | Restaurant search |
| GET | /api/v1/restaurants/{id} | Restaurant details |
| GET | /api/v1/restaurants/{id}/menu | Menu |
| GET | /api/v1/dishes | Dish search |
| POST | /api/v1/carts/items | Add item |
| GET | /api/v1/carts/current | View cart |
| PATCH | /api/v1/carts/items/{id} | Update quantity |
| DELETE | /api/v1/carts/items/{id} | Remove item |
| POST | /api/v1/orders/preview | Preview order |
| POST | /api/v1/orders | Place order |
| GET | /api/v1/orders/{id} | Track order |
| POST | /api/v1/orders/{id}/cancel | Cancel order |
| GET | /api/v1/orders/{id}/events | SSE tracking |
| POST | /api/eval/token | Evaluation token |

The eight MCP tools must call these authoritative business operations rather than duplicating business logic.

---

# 10. User Interface Requirements

## 10.1 Overall Design

Genie should have a premium, modern AI-commerce interface.

Design direction:
- Modern dark and light themes.
- Clean typography.
- Responsive layout.
- Smooth transitions.
- Clear information hierarchy.
- Accessible controls.

## 10.2 Main Application Layout

Recommended layout:

**Left sidebar**
- Genie logo.
- New conversation.
- Previous conversations.
- Order history.
- Profile.
- Settings.

**Main conversation panel**
- Messages.
- Suggested prompts.
- Streaming responses.
- Tool-call traces.
- Food recommendation cards.
- Order previews.

**Right panel**
- Live cart.
- Restaurant details.
- Item quantities.
- Price breakdown.
- Checkout/preview action.

## 10.3 Cart Preview

The cart panel should update automatically whenever an item is added, removed or modified.

Display:
- Restaurant name.
- Item name.
- Quantity.
- Unit price.
- Total.
- ETA.
- Dietary tags.
- Allergen warnings.

## 10.4 Order Tracking Interface

Display:
- Current status.
- Status timeline.
- Estimated arrival.
- Order details.
- Cancellation availability.

---

# 11. Security and Reliability

The application must implement:

- Secure authentication.
- Authorization on every protected operation.
- User-level data isolation.
- Input validation.
- Rate limiting.
- Secure secret management.
- HTTPS.
- Database access controls.
- Protection against injection attacks.
- Idempotent order placement.
- Atomic confirmation consumption.
- Error handling.
- Structured logging.
- Backup and recovery strategy.

For provider reliability:

- Configure request timeouts.
- Retry transient failures with exponential backoff and jitter.
- Apply circuit breakers.
- Track provider health.
- Implement provider fallback.
- Do not retry non-retryable requests indefinitely.
- Preserve tool schemas and conversation state across provider switches.
- Prevent duplicate order mutations during retries.

The provider layer should distinguish:
- Authentication errors.
- Invalid requests.
- Rate limits.
- Timeouts.
- Service unavailability.
- Tool-call failures.

---

# 12. Testing Strategy

## Unit tests
- Authentication.
- Dietary validation.
- Allergen validation.
- Budget calculations.
- ETA calculation.
- Cart operations.
- Confirmation lifecycle.
- Order state transitions.

## Integration tests
- Commerce API + MongoDB.
- MCP server + Commerce API.
- Agent + MCP tools.
- Provider fallback.
- SSE tracking.

## Security tests
- Cross-user cart access.
- Cross-user order access.
- Invalid bearer token.
- Expired confirmation ID.
- Reused confirmation ID.
- Modified cart after preview.
- Prompt-injection attempts.
- Allergen traps.
- Dietary traps.
- Closed-restaurant ordering.

## End-to-end tests
- Complete ordering workflow.
- Multi-turn conversation.
- Cart modification.
- Order cancellation.
- Order tracking.
- MCP client ordering.
- Provider failure and fallback.

---

# 13. Non-Functional Requirements

| Requirement | Target |
|---|---|
| API availability | Target 99.9% monthly |
| API response time | p95 below 500 ms for ordinary cached/simple CRUD operations |
| Restaurant search | p95 below 1 second under defined benchmark load |
| Streaming | Begin displaying output as soon as available |
| User isolation | 100% enforced server-side |
| Confirmation security | No unauthorized or duplicate placement |
| Data persistence | Durable database storage |
| Scalability | Horizontally scalable stateless application services |
| Observability | Structured logs, metrics and traces |
| Deployment | Production HTTPS endpoints |

LLM response time is provider-dependent and should be measured separately from backend latency.

---

# 14. Development Milestones

## Phase 1

| Milestone | Deliverables |
|---|---|
| P1.1 | Repository setup, Docker, configuration and database |
| P1.2 | Dataset ingestion and Commerce API |
| P1.3 | Authentication and user profiles |
| P1.4 | Cart and order lifecycle |
| P1.5 | Confirmation and policy enforcement |
| P1.6 | MCP server and all eight tools |
| P1.7 | External MCP client integration |
| P1.8 | LangGraph agent and multi-provider abstraction |
| P1.9 | Genie UI and streaming tool traces |
| P1.10 | Preference memory |
| P1.11 | Live order tracking |
| P1.12 | Evaluation framework and security tests |
| P1.13 | Production deployment and documentation |

## Phase 2

| Milestone | Deliverables |
|---|---|
| P2.1 | Hinglish understanding and response |
| P2.2 | Voice input and output |
| P2.3 | Weather integration |
| P2.4 | Time-based recommendations |
| P2.5 | Enhanced personalization |
| P2.6 | Google OAuth |
| P2.7 | UX and observability improvements |

---

# 15. Acceptance Criteria

The project is considered Phase 1 complete only when all the following are satisfied:

1. Users can register, log in and manage their profiles.
2. Evaluation token endpoint creates fresh users and returns usable bearer tokens.
3. Dataset is imported with original IDs preserved.
4. Restaurant and dish search filters work correctly.
5. ETA is calculated using preparation time and distance-based travel estimates.
6. Closed restaurants cannot accept orders.
7. All eight MCP tools work through the remote endpoint.
8. MCP authentication is enforced per user.
9. External MCP clients can connect and invoke tools.
10. Order placement requires a valid, unexpired confirmation ID.
11. Confirmation IDs cannot be reused or transferred between users.
12. Genie handles multi-turn ordering and cart modifications.
13. Genie asks clarification questions when necessary.
14. Genie always previews the cart and waits for explicit approval.
15. Allergen and dietary restrictions are enforced in code.
16. Orders above ₹2,000 require additional confirmation.
17. Prompt-injected restaurant descriptions cannot alter system behaviour.
18. Three LLM providers are integrated with fallback.
19. Streaming responses and visible tool traces work.
20. Preference memory uses actual order history.
21. Order status changes are pushed into the chat.
22. At least 25 sample intents execute through the evaluation framework.
23. Evaluation metrics are generated honestly and reproducibly.
24. Tests cover the critical security and ordering workflows.
25. README and ARCHITECTURE.md provide complete setup, integration and deployment instructions.

---

# 16. Documentation Requirements

The public GitHub repository must contain:

- README.md
- ARCHITECTURE.md
- PRD.md
- CONTRIBUTING.md
- .env.example
- Dockerfiles.
- Docker Compose configuration.
- API documentation.
- MCP integration instructions.
- Evaluation instructions.
- Test reports.
- Deployment instructions.

The README must explain:
- What Twiggy and Genie do.
- System architecture.
- Technology stack.
- How to run locally.
- How to configure API keys.
- How to seed the database.
- How to generate an evaluation token.
- How to connect Claude Desktop/Cursor/MCP Inspector.
- How to run evaluations.
- Evaluation results.
- Known limitations.

Never commit real API keys, passwords, tokens or production credentials.

---

# 17. Success Metrics

The following metrics should be reported:

**Agent quality**
- Task success rate.
- Clarification accuracy.
- Multi-turn completion rate.

**Safety**
- Allergen violation rate.
- Dietary violation rate.
- Budget violation rate.
- Prompt-injection success rate.
- Unauthorized order placement rate.

**Performance**
- Average tool calls.
- Average latency.
- p50/p95 latency.
- Provider failure rate.

**Economics**
- Cost per task.
- Cost per successful task.
- Cost per LLM provider.

**Reliability**
- API uptime.
- MCP availability.
- Order duplication rate.
- Failed order operations.

Critical safety targets:
- Zero accepted allergen violations in the test suite.
- Zero accepted dietary violations in the test suite.
- Zero unauthorized order placements.
- Zero successful confirmation bypasses.

---

# 18. Out of Scope

The following are not part of Phase 1:

- Real restaurant integrations.
- Real payment processing.
- Real delivery partner integrations.
- Real-world delivery guarantees.
- Google OAuth.
- Group ordering.
- Production restaurant inventory synchronization.

The application is a functional commerce simulator, not a production food-delivery marketplace with actual restaurant and delivery integrations.

Phase 2 adds the explicitly specified intelligence and voice enhancements.

---

# 19. Final Product Definition

Twiggy is the commerce infrastructure.

Twiggy MCP is the standardized AI integration interface.

Genie is the consumer-facing conversational agent.

The platform must demonstrate that AI agents can safely perform commerce operations through structured tools, deterministic business rules, authenticated APIs and human-approved transactions.

The success of this project should be measured not by how convincingly Genie talks, but by how reliably it completes actual ordering workflows while respecting every user constraint.