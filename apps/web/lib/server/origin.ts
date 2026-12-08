// Pure validation of the gateway's server-side configuration (no "server-only" import, so it can be unit-tested).
// Fails closed: a missing, template-placeholder or plain-http public origin stops the gateway instead of sending a
// student's session token to the wrong place.

export const PLACEHOLDER = "REPLACE_ME";
const LOOPBACK = new Set(["127.0.0.1", "localhost", "[::1]"]);

export class GatewayConfigError extends Error {}

export function validateApiOrigin(raw: string | undefined): string {
  if (!raw) throw new GatewayConfigError("API_ORIGIN is not configured");
  if (raw.includes(PLACEHOLDER)) throw new GatewayConfigError("API_ORIGIN still contains a template placeholder");
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    throw new GatewayConfigError("API_ORIGIN is not a valid URL");
  }
  if (url.username || url.password) throw new GatewayConfigError("API_ORIGIN must not contain credentials");
  if (url.pathname !== "/" || url.search || url.hash) {
    throw new GatewayConfigError("API_ORIGIN must be an origin (scheme, host and optional port) only");
  }
  if (url.protocol !== "https:" && !(url.protocol === "http:" && LOOPBACK.has(url.hostname))) {
    throw new GatewayConfigError("API_ORIGIN must use https (plain http is allowed only for loopback)");
  }
  return url.origin;
}

/** The secret the API checks (X-Gateway-Secret). Required in production builds; never a template placeholder. */
export function validateGatewaySecret(raw: string | undefined, nodeEnv: string | undefined): string | null {
  if (raw && raw.includes(PLACEHOLDER)) {
    throw new GatewayConfigError("API_GATEWAY_SECRET still contains a template placeholder");
  }
  if (!raw) {
    if (nodeEnv === "production") throw new GatewayConfigError("API_GATEWAY_SECRET is required in production");
    return null;
  }
  return raw;
}
