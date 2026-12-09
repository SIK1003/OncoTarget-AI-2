import type { NextConfig } from "next";

// NEXT_PUBLIC_API_URL is baked into the pages at build time. On Vercel, a missing
// value would ship a site that calls the visitor's own computer.
if (process.env.VERCEL && !process.env.NEXT_PUBLIC_API_URL) {
  throw new Error("Set NEXT_PUBLIC_API_URL to the API's public URL in the Vercel project settings.");
}

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // The Docker image runs the standalone server; Vercel does its own packaging.
  output: process.env.VERCEL ? undefined : "standalone",
};

export default nextConfig;
