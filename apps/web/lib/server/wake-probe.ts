// The upstream half of /api/wake: one GET /health per call, unless the host recently answered 429. Then nothing is
// sent until its Retry-After has passed, so page reloads cannot add to the limit the visitor's own requests share.
// A caller-supplied `reserve` (lib/server/wake-limit.ts) is asked before anything is sent.
// The probe is given only the API origin, so nothing from the visitor's request can be forwarded.
// The pause is a timestamp in one Worker isolate (best effort; promises must not be shared between Worker requests).
// Pure (fetch and clock injectable) so it is unit-tested without a network.

/** Render holds the request that starts a boot until the app answers (~40 s seen), so do not hang up on it early. */
export const WAKE_PROBE_TIMEOUT_MS = 60_000;
/** Pause after a 429 without a usable Retry-After, and the longest pause a Retry-After can ask for. */
export const WAKE_PAUSE_DEFAULT_MS = 30_000;
export const WAKE_PAUSE_MAX_MS = 300_000;

export type ProbeResult = { awake: boolean; retryAfterMs: number | null };

export type ProbeOptions = {
  fetchImpl?: (url: string, init: RequestInit) => Promise<Response>;
  now?: () => number;
};

/** Retry-After as milliseconds from `now` (seconds or an HTTP date), bounded. */
function pauseMs(retryAfter: string | null, now: number): number {
  const value = retryAfter?.trim() ?? "";
  const ms = /^\d+$/.test(value) ? Number(value) * 1_000 : Date.parse(value) - now;
  return ms > 0 ? Math.min(ms, WAKE_PAUSE_MAX_MS) : WAKE_PAUSE_DEFAULT_MS;
}

/** Asked just before the upstream call: null to go ahead, else how long the caller must wait (ms). */
export type Reserve = () => Promise<number | null>;

export function createWakeProbe(
  options: ProbeOptions = {},
): (origin: string, reserve?: Reserve) => Promise<ProbeResult> {
  const fetchImpl = options.fetchImpl ?? ((u: string, i: RequestInit) => fetch(u, i));
  const now = options.now ?? Date.now;
  let pausedUntil = 0;

  return async (origin, reserve) => {
    const left = pausedUntil - now();
    if (left > 0) return { awake: false, retryAfterMs: left };
    const wait = (await reserve?.()) ?? null;
    if (wait !== null) return { awake: false, retryAfterMs: wait };
    try {
      const response = await fetchImpl(`${origin}/health`, {
        cache: "no-store",
        redirect: "manual",
        signal: AbortSignal.timeout(WAKE_PROBE_TIMEOUT_MS),
      });
      await response.body?.cancel().catch(() => undefined);
      if (response.status !== 429) return { awake: response.ok, retryAfterMs: null };
      const pause = pauseMs(response.headers.get("retry-after"), now());
      pausedUntil = now() + pause;
      console.warn(`wake_rate_limited pause_ms=${pause}`);
      return { awake: false, retryAfterMs: pause };
    } catch {
      // Unreachable or slow: the visitor's own requests still wait out the boot.
      return { awake: false, retryAfterMs: null };
    }
  };
}
