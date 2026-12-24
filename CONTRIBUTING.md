# Contributing
- Run `ruff check .`, `pytest -q -rs` and `npm run build` (in `apps/genie-web`) before committing.
- Business rules belong in commerce-api. MCP tools and the agent only call it.
- Add a test with every rule change, especially diet, allergen, budget and confirmation rules.
- Never commit `.env`, keys or tokens. Do not edit `data/seed`.
