/** @type {import('next').NextConfig} */
const backend = process.env.API_BACKEND_URL || "http://127.0.0.1:8000";

const nextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [
      {
        source: "/api/dashboard/:path*",
        destination: `${backend}/api/dashboard/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
