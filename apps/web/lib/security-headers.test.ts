// The Worker build (vinext) applies next.config `headers()` with its own matcher, not Next.js's. Run that matcher on
// the real config so a rule that silently skips a path (as "/:path*" skipped "/") fails here, not in production.
import assert from "node:assert/strict";
import { test } from "node:test";
import { matchHeaders } from "vinext/config/config-matchers";
import nextConfig from "../next.config.ts";

const REQUIRED = [
  "Content-Security-Policy",
  "X-Content-Type-Options",
  "Referrer-Policy",
  "X-Frame-Options",
  "Permissions-Policy",
];

const CTX = { headers: new Headers(), cookies: {}, query: new URLSearchParams(), host: "localhost" };

/** The headers vinext would add for this path, from the real next.config rules (ours use no has/missing). */
async function headersFor(pathname: string): Promise<{ key: string; value: string }[]> {
  const rules = (await nextConfig.headers!()).map(({ source, headers }) => ({ source, headers }));
  return matchHeaders(pathname, rules, CTX);
}

const PATHS = ["/", "/upload", "/usage", "/documents/abc", "/questions/abc", "/admin", "/api/session", "/api/v1/documents", "/nope/"];

test("every page and gateway path gets each security header exactly once under vinext's matcher", async () => {
  for (const pathname of PATHS) {
    const keys = (await headersFor(pathname)).map((h) => h.key.toLowerCase());
    for (const name of REQUIRED) {
      assert.equal(keys.filter((k) => k === name.toLowerCase()).length, 1, `${name} on ${pathname}`);
    }
  }
});

test("the CSP still allows Turnstile, KaTeX fonts and upload previews, and forbids framing", async () => {
  const csp = (await headersFor("/")).find((h) => h.key === "Content-Security-Policy")?.value ?? "";
  const directive = (name: string) => csp.split("; ").find((d) => d.startsWith(`${name} `)) ?? "";
  assert.match(directive("script-src"), /https:\/\/challenges\.cloudflare\.com/);
  assert.match(directive("frame-src"), /https:\/\/challenges\.cloudflare\.com/);
  assert.match(directive("font-src"), /'self'/);
  assert.match(directive("img-src"), /blob:/);
  assert.equal(directive("frame-ancestors"), "frame-ancestors 'none'");
  assert.equal(directive("object-src"), "object-src 'none'");
});
