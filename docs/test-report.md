# Test report

71 passed, 0 failed, 0 skipped; `ruff check` clean. Linux, Python 3.12, MongoDB 8.0.

| File | Tests | Covers |
|---|---:|---|
| test_foundation | 7 | Health, errors, dataset integrity |
| test_catalog | 10 | Hours, diet and allergen rules, search |
| test_mongo | 1 | Repeatable seeding |
| test_accounts | 7 | Signup, tokens, refresh, eval token |
| test_orders | 8 | Cart, confirmation, lifecycle, tracking, preferences |
| test_guardrails | 6 | Budget, high value, injection |
| test_mcp | 2 | Official MCP client end to end |
| test_llm | 11 | Retry and fallback (simulated providers) |
| test_agent | 2 | Confirmation gate (scripted model) |
| test_evaluation | 2 | Judging and reports (scripted model) |
| test_ratelimit | 1 | Rate limiter |
| test_search_filters | 14 | Every search filter, ETA values |

Not covered: live LLM calls, browser tests of the web app, load or latency targets, Docker builds,
deployment, third-party MCP clients.
