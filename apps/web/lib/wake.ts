// Browser side of the cold-start wait. Render Free spins the API down and its edge can reject requests
// for a while before it holds one and boots (lib/server/upstream-retry.ts), but one gateway request waits at most ~90 s (lib/server/upstream-retry.ts), the longest that has
// been seen to come back through Cloudflare. When the gateway gives up with `details.still_waking` (every attempt was
// answered by Render's edge, so the API never saw the request), the same request is sent again, after the same quiet time the gateway keeps
// after a rejection: asking sooner keeps the rejections coming.
//
// Bounds: no new request starts once CLIENT_WAKE_MS has passed since the first one, so the last upstream attempt starts
// ≤ 190 + 90 = 280 s after the first call: inside the 300 s life of a Turnstile token, which the API has not yet seen.
// Each request is ≤ ~90 s, so no single browser or Cloudflare connection is held longer than before. Anything else
// (app errors, 4xx, 429, an edge 504, a timeout, a dropped connection) is thrown at once: it may have reached the app.
// Pure (call, sleep, clock injectable) so it is unit-tested without a network; no imports, safe for client bundles.

export const CLIENT_WAKE_MS = 190_000;
export const CLIENT_WAKE_PAUSE_MS = 65_000; // = EDGE_QUIET_MS (a test keeps them equal)

/** True for the gateway's 503 that says the API never received the request (safe to send again, even a POST). */
export function isStillWaking(error: unknown): boolean {
  if (typeof error !== "object" || error === null) return false;
  const e = error as { status?: unknown; code?: unknown; details?: unknown };
  const details = e.details as { still_waking?: unknown } | null | undefined;
  return e.status === 503 && e.code === "service_unavailable" && details?.still_waking === true;
}

export type UntilAwakeOptions = {
  deadlineMs?: number;
  pauseMs?: number;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
};

const defaultSleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/** Runs `call`; while it fails with a still-waking 503 and the deadline allows, pauses and runs it again. */
export async function untilAwake<T>(call: () => Promise<T>, options: UntilAwakeOptions = {}): Promise<T> {
  const deadlineMs = options.deadlineMs ?? CLIENT_WAKE_MS;
  const pauseMs = options.pauseMs ?? CLIENT_WAKE_PAUSE_MS;
  const sleep = options.sleep ?? defaultSleep;
  const now = options.now ?? Date.now;
  const started = now();
  for (;;) {
    try {
      return await call();
    } catch (error) {
      if (!isStillWaking(error) || now() - started + pauseMs > deadlineMs) throw error;
      await sleep(pauseMs);
    }
  }
}

type WakeFetch = (url: string, init: RequestInit) => Promise<unknown>;

/**
 * One GET /api/wake however often it is called: the Worker sends at most one GET /health (public, no database, no
 * session, no cost). Fire and forget: a failure or a 429 changes nothing and is not retried.
 */
export function createPrewarm(fetchImpl: WakeFetch = (u, i) => fetch(u, i)): () => void {
  let sent = false;
  return () => {
    if (sent) return;
    sent = true;
    void fetchImpl("/api/wake", { cache: "no-store", credentials: "omit" }).catch(() => undefined);
  };
}

/** Once per page load. */
export const prewarm = createPrewarm();

/**
 * What the gate does once on mount. A visitor without a session wakes the API here, before the Turnstile widget even
 * loads; their session is created later, by the widget's token (at once only without a site key, in development).
 * A returning visitor's session check already wakes the API, so no extra request is sent.
 */
export function startGate(
  visitor: { hasSessionCookie: boolean; turnstileSiteKey: string },
  actions: { prewarm: () => void; check: () => void; createWithoutToken: () => void },
): void {
  if (visitor.hasSessionCookie) return actions.check();
  actions.prewarm();
  if (!visitor.turnstileSiteKey) actions.createWithoutToken();
}
