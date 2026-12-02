import type { NextConfig } from "next";

// Set on Vercel: the backend lives on another host, and /api/* is proxied to it
// so the browser sees a single origin (admin cookies work without CORS).
const BACKEND_URL = (process.env.BACKEND_URL ?? "").replace(/\/$/, "");

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  async rewrites() {
    return BACKEND_URL
      ? [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }]
      : [];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};

export default nextConfig;
