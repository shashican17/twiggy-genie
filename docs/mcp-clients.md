# Connecting MCP clients

Endpoint: `http://localhost:8001/mcp` (Streamable HTTP). Send `Authorization: Bearer <token>`.
Get a token (PowerShell); it lasts 24 hours:

```powershell
$body = @{diet="veg"; allergens=@("peanut"); city="Bengaluru"; budget=500} | ConvertTo-Json
(Invoke-RestMethod -Method Post http://localhost:8000/api/eval/token -ContentType application/json -Body $body).token
```

## MCP Inspector
Run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, enter the URL and add the header.

## Cursor (`.cursor/mcp.json`)
```json
{"mcpServers": {"twiggy": {"url": "http://localhost:8001/mcp",
  "headers": {"Authorization": "Bearer <token>"}}}}
```

## Claude Desktop (`claude_desktop_config.json`)
Uses the third-party `mcp-remote` bridge to send the header.
```json
{"mcpServers": {"twiggy": {
  "command": "npx",
  "args": ["-y", "mcp-remote", "http://localhost:8001/mcp", "--header", "Authorization:${AUTH}"],
  "env": {"AUTH": "Bearer <token>"}}}}
```

Never commit a real token. These three client setups have not been tested yet.
Set `MCP_ALLOWED_HOSTS` to your public hostname when deploying. Calls are limited to 120 a minute per user.
