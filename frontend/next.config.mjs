/** @type {import('next').NextConfig} */
const backend = process.env.BACKEND_URL || "http://backend:8000";

export default {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  // In development the Next server proxies API calls; in production Nginx routes /api to Django.
  async rewrites() {
    return process.env.NODE_ENV === "production" ? [] : [
      { source: "/api/:path*", destination: `${backend}/api/:path*/` },
      { source: "/verify/:path*", destination: `${backend}/verify/:path*/` },
    ];
  },
  trailingSlash: false,
  skipTrailingSlashRedirect: true,
};
