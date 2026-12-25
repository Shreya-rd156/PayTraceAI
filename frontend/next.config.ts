import type { NextConfig } from "next";

// The browser only talks to this website. Next.js passes every /api request on
// to the Python backend, so the login cookie stays on one address.
const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backendUrl}/api/:path*` }];
  },
};

export default nextConfig;
