/** @type {import('next').NextConfig} */
// Where /api and /verify are forwarded:
// - Docker/Nginx production: unset – Nginx routes /api to Django, so no rewrites are added.
// - Vercel: set BACKEND_URL (https://…) in the project's environment variables.
// - Development: defaults to the compose service name.
const backend = process.env.BACKEND_URL || (process.env.NODE_ENV === "production" ? "" : "http://backend:8000");

export default {
  // Vercel builds its own output; the Docker image uses the standalone server.
  output: process.env.VERCEL ? undefined : "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  async rewrites() {
    return backend ? [
      { source: "/api/:path*", destination: `${backend}/api/:path*/` },
      { source: "/verify/:path*", destination: `${backend}/verify/:path*/` },
    ] : [];
  },
  trailingSlash: false,
  skipTrailingSlashRedirect: true,
};
