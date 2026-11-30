import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: "https://fishreview-api-tshhnjycjq-ew.a.run.app/api/:path*",
      },
    ];
  },
};

export default nextConfig;
