# API

Interactive schemas are at `/docs` on each service. Send `Authorization: Bearer <token>`.

| Service | Endpoints |
|---|---|
| Commerce `:8000` | `/api/v1/auth/{signup,login,refresh,logout}`, `/api/eval/token` |
| | `/api/v1/users/me`, `/api/v1/users/me/preferences` |
| | `/api/v1/restaurants`, `/{id}`, `/{id}/menu`, `/api/v1/dishes` |
| | `/api/v1/carts/current`, `/api/v1/carts/items` |
| | `/api/v1/orders`, `/preview`, `/{id}`, `/{id}/cancel`, `/{id}/events` |
| MCP `:8001` | `/mcp` (Streamable HTTP, 12 tools) |
| Genie `:8002` | `/chat`, `/chat/stream`, `/chats`, `/chats/{id}`, `/chat/{id}/confirm` |

Money fields ending in `_paise` are 1/100 rupee. Errors are `{"error": {code, message, details}}`.
