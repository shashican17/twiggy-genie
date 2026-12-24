# Deployment: MongoDB Atlas, Render, Vercel

Not yet tested on a live account. Check current plan prices before creating anything.

1. **Atlas.** Create a cluster and a database user with read/write on `twiggy` only. Allow your IP
   and Render's outbound IPs. Copy the `mongodb+srv://` connection string.
2. **Seed** (PowerShell, from the project root):
   `$env:MONGODB_URI="<connection string>"; python scripts/seed.py; Remove-Item Env:MONGODB_URI`
3. **Render.** Push to a private GitHub repo, then New > Blueprint and select it (`render.yaml`).
   Enter the prompted values. Service URLs are shown after creation; then set:
   - `COMMERCE_API_URL`: the commerce service URL
   - `MCP_SERVER_URL`: the MCP service URL followed by `/mcp`
   - `MCP_ALLOWED_HOSTS`: `["<mcp hostname>"]`
4. **Vercel.** Import the repo with root directory `apps/genie-web`. Set `COMMERCE_API_URL` and
   `GENIE_AGENT_URL` before building, because the proxy targets are fixed at build time.
5. **Verify.** Open each `/health/ready`, request an eval token, connect MCP Inspector to
   `https://<mcp hostname>/mcp`, then place and track one order in the web app.

## Known limits
- `CLOCK_OVERRIDE` is refused in production, so ordering follows restaurant hours (IST).
- Behind the proxies, clients can share an IP, so login and eval-token limits act almost globally.
  Raise `AUTH_RATE_LIMIT_PER_MINUTE` if needed.
- MCP and chat limits are per instance. Run one instance of each.
- Atlas backups depend on the cluster tier; confirm yours has them.
- No OpenTelemetry tracing; logs are JSON with correlation IDs, and Sentry is optional.
- Streaming through the Vercel proxy is unverified.
