import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

// `next build` writes the interface to out/ as plain files, which the API
// serves (api/web_ui.py): no Node.js server in production.
const production: NextConfig = {
  output: "export",
  images: { unoptimized: true },
};

// Next.js dev server blocks cross-origin requests (including the HMR
// websocket) from any host not in this list, to guard against DNS
// rebinding. Set NEXT_ALLOWED_DEV_ORIGINS (comma-separated hostnames, no
// protocol/port) to access the dev server from a LAN IP or custom hostname.
const allowedDevOrigins = (process.env.NEXT_ALLOWED_DEV_ORIGINS ?? "")
  .split(",")
  .map((s) => s.trim())
  .filter(Boolean);

// `next dev` runs next to the API and forwards /api/* and /config to it.
const development: NextConfig = {
  images: { unoptimized: true },
  ...(allowedDevOrigins.length > 0 ? { allowedDevOrigins } : {}),
  experimental: {
    // Uploads go through the forwarding too; the default limit is 10 MB.
    proxyClientMaxBodySize: "100mb",
    // The default of 30s is shorter than the browser client's own budget
    // (DEFAULT_API_TIMEOUT_MS = 600000 in src/lib/api/client.ts).
    proxyTimeout: 600_000,
  } as NextConfig["experimental"],
  async rewrites() {
    const api = process.env.INTERNAL_API_URL || "http://localhost:5055";
    return [
      { source: "/api/:path*", destination: `${api}/api/:path*` },
      { source: "/config", destination: `${api}/config` },
    ];
  },
  async redirects() {
    return [
      { source: "/settings/api-keys", destination: "/settings/models", permanent: true },
    ];
  },
};

export default function config(phase: string): NextConfig {
  return phase === PHASE_DEVELOPMENT_SERVER ? development : production;
}
