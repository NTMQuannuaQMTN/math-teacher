// Pre-warm: the landing calls this once on load so a sleeping Render API starts booting while the visitor reads and
// passes the challenge. Exactly one upstream GET /health (public on the API: no gateway secret, no database, no rate
// limit, no session, no cost); no retries here, since Render's edge starts the boot on the first request. Nothing from
// the visitor's request is forwarded (no cookies, no headers). The answer only says whether the app replied.
import { apiOrigin } from "@/lib/server/gateway";

const WAKE_PROBE_TIMEOUT_MS = 10_000;

export async function GET(): Promise<Response> {
  let awake = false;
  try {
    const response = await fetch(`${apiOrigin()}/health`, {
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(WAKE_PROBE_TIMEOUT_MS),
    });
    awake = response.ok;
    await response.body?.cancel().catch(() => undefined);
  } catch {
    // Not configured (fail closed), unreachable or slow: the visitor's own requests still wait out the boot.
  }
  return Response.json({ awake }, { headers: { "cache-control": "no-store" } });
}
