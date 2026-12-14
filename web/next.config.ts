import type { NextConfig } from "next";

// NEXT_PUBLIC_API_URL is baked into the pages at build time. On Vercel, a missing
// value would ship a site that calls the visitor's own computer.
if (process.env.VERCEL && !process.env.NEXT_PUBLIC_API_URL) {
  throw new Error("Set NEXT_PUBLIC_API_URL to the API's public URL in the Vercel project settings.");
}

// Headers sent with every page. The enforced policy blocks framing, plugins and base-tag tricks.
// The stricter script and connection policy is report-only: it logs in the browser console
// and blocks nothing, so the 3D viewer and payments cannot break while it is being checked.
const apiOrigin = (() => {
  try {
    return new URL(process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").origin;
  } catch {
    return "";
  }
})();

const strictPolicy = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://checkout.razorpay.com",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: https:",
  "font-src 'self' data:",
  `connect-src 'self' ${apiOrigin} https://files.rcsb.org https://data.rcsb.org https://www.ebi.ac.uk https://cdnjs.cloudflare.com`,
  "frame-src https://api.razorpay.com https://checkout.razorpay.com",
  "worker-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'" },
  { key: "Content-Security-Policy-Report-Only", value: strictPolicy },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  // Sign-in and reset links carry a token in the address; other sites only ever see the origin.
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  // The Docker image runs the standalone server; Vercel does its own packaging.
  output: process.env.VERCEL ? undefined : "standalone",
};

export default nextConfig;
