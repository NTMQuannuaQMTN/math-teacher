// Browser side of the cold-start wait. Render Free spins the API down; its cold start has taken 2–3 min
// (2026-12-29/30), but one gateway request waits at most ~90 s (lib/server/upstream-retry.ts), the longest that has
// been seen to come back through Cloudflare. When the gateway gives up with `details.still_waking` (every attempt was
// answered by Render's edge, so the API never saw the request), the same request is sent again.
//
// Bounds: no new request starts once CLIENT_WAKE_MS has passed since the first one, so the last upstream attempt starts
// ≤ 190 + 90 = 280 s after the first call: inside the 300 s life of a Turnstile token, which the API has not yet seen.
// Each request is ≤ ~90 s, so no single browser or Cloudflare connection is held longer than before. Anything else
// (app errors, 4xx, 429, an edge 504, a timeout, a dropped connection) is thrown at once: it may have reached the app.
// Pure (call, sleep, clock injectable) so it is unit-tested without a network; no imports, safe for client bundles.

export const CLIENT_WAKE_MS = 190_000;
export const CLIENT_WAKE_PAUSE_MS = 2_000;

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

let prewarmed = false;

/**
 * Starts waking the API when the landing mounts, so it is (nearer to) up by the time the visitor has passed the
 * challenge. One GET /api/wake per page load: the Worker sends one GET /health (public, no database, not rate-limited,
 * no session, no cost). Fire and forget: a failure changes nothing.
 */
export function prewarm(fetchImpl: (url: string, init: RequestInit) => Promise<unknown> = (u, i) => fetch(u, i)): void {
  if (prewarmed) return;
  prewarmed = true;
  void fetchImpl("/api/wake", { cache: "no-store", credentials: "omit" }).catch(() => undefined);
}
