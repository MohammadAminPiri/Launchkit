import type { NextConfig } from "next";

// Where the Next.js server reaches FastAPI. Read at build time (rewrites are baked
// into the build). In production Caddy routes /api/* itself, so this is only the
// path the browser takes in development.
const apiUrl = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  // Development only. The default spot (bottom-left) is where the dashboard sidebar
  // has its Sign out button; when the badge expands there it swallows the click.
  devIndicators: { position: "bottom-right" },
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // Same-origin API: the browser always calls /api/*, so auth cookies need no CORS.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
