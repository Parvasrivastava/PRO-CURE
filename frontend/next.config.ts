import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Document uploads wait for the AI extraction (with retries); the default proxy timeout is 30 s.
  experimental: { proxyTimeout: 200_000 },
  async rewrites() {
    const backend = process.env.BACKEND_URL || "http://localhost:8000";
    return [{ source: "/api/v1/:path*", destination: `${backend}/api/v1/:path*` }];
  },
};

export default nextConfig;
