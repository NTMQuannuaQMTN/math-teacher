// Pre-warm: the gate calls this once on mount so a sleeping Render API starts booting while the visitor reads and
// passes the challenge. At most one upstream GET /health (public on the API: no gateway secret, no database, no
// session, no cost); no retries here, since Render's edge starts the boot on the first request. Nothing from the
// visitor's request is forwarded (no cookies, no headers). The answer only says whether the app replied, or 429 with
// Retry-After while the host is limiting us (lib/server/wake-probe.ts).
import { apiOrigin } from "@/lib/server/gateway";
import { createWakeProbe } from "@/lib/server/wake-probe";

const probe = createWakeProbe();

export async function GET(): Promise<Response> {
  const headers = new Headers({ "cache-control": "no-store" });
  let origin: string;
  try {
    origin = apiOrigin();
  } catch {
    return Response.json({ awake: false }, { headers }); // not configured (fail closed)
  }
  const { awake, retryAfterMs } = await probe(origin);
  if (retryAfterMs === null) return Response.json({ awake }, { headers });
  headers.set("retry-after", String(Math.ceil(retryAfterMs / 1_000)));
  return Response.json({ awake }, { status: 429, headers });
}
