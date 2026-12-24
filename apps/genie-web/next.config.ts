import type { NextConfig } from "next";

const api = process.env.COMMERCE_API_URL ?? "http://localhost:8000";
const agent = process.env.GENIE_AGENT_URL ?? "http://localhost:8002";

// Same-origin proxy, so the backend needs no CORS rules.
const config: NextConfig = {
  experimental: { proxyTimeout: 120_000 },
  // Stops Next.js adopting a lockfile from a parent folder.
  turbopack: { root: process.cwd() },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${api}/api/:path*` },
      { source: "/agent/:path*", destination: `${agent}/:path*` },
    ];
  },
};
export default config;
