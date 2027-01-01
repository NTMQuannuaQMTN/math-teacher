// Pre-warm: the gate calls this once on mount so a sleeping Render API starts booting while the visitor reads and
// passes the challenge. At most one upstream GET /health (public on the API: no gateway secret, no database, no
// session, no cost); no retries here, since Render's edge starts the boot on the first request. Nothing from the
// visitor's request is forwarded (no cookies, no headers). The answer only says whether the app replied, or 429 with
// Retry-After while the host is limiting us (lib/server/wake-probe.ts) or our own limit is reached
// (lib/server/wake-limit.ts: this route needs no session, so it must not be able to keep the API awake).
// The visitor's address is only the key of that limit; it is neither forwarded nor stored.
import { apiOrigin } from "@/lib/server/gateway";
import { inviteStore } from "@/lib/server/invite-store";
import { createWakeLimit } from "@/lib/server/wake-limit";
import { createWakeProbe } from "@/lib/server/wake-probe";

const probe = createWakeProbe();
const limit = createWakeLimit(inviteStore);

export async function GET(request: Request): Promise<Response> {
  const headers = new Headers({ "cache-control": "no-store" });
  let origin: string;
  try {
    origin = apiOrigin();
  } catch {
    return Response.json({ awake: false }, { headers }); // not configured (fail closed)
  }
  const { awake, retryAfterMs } = await probe(origin, () =>
    limit(request.headers.get("cf-connecting-ip") ?? "unknown"));
  if (retryAfterMs === null) return Response.json({ awake }, { headers });
  headers.set("retry-after", String(Math.ceil(retryAfterMs / 1_000)));
  return Response.json({ awake }, { status: 429, headers });
}
