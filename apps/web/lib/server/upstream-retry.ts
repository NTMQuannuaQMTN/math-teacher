// Waits out a cold API host (Render Free spins the instance down) instead of showing the visitor
// "service_unavailable" on the first try.
//
// How a cold start behaves (measured 2027-01-02): Render either HOLDS the request and answers it once the app is up
// (~40 s), or its edge rejects it at once (502 `x-render-routing: no-deploy`, or a plain-text 429), for the Worker and
// for direct requests alike. The rejections lasted ~2 and ~6 min that day, whatever the spacing of the requests (a
// 65 s pause did not end them; one request was accepted 7 s after a rejection). Why is unknown (host side). So this
// wait cannot cover every cold start; it asks at an even EDGE_PAUSE_MS pace, which covers the time without a burst.
//
// What is retried, and why it cannot duplicate work:
// - An "edge" response is a 429/502/503/504 that the app did not produce: Render marks every response that came from the
//   app with `x-render-origin-server`, and the app's own errors are JSON with a request_id. Neither is retried.
// - Safe requests (GET/HEAD): edge 429/502/503/504, attempt timeouts and network errors are retried.
// - Anything else (POST/PUT/PATCH/DELETE: session creation, uploads, solves): only an edge 429/502/503, i.e. the host
//   had no app to hand the request to. A 504, a timeout or a dropped connection may mean the app already started the
//   work (a paid solve, an OCR job, a spent Turnstile token), so those fail at once, as before.
// - Other 4xx and every app-generated status (its own 429 is JSON) pass straight through.
// The wait is bounded: no new attempt starts once `budgetMs` has elapsed, so a request takes at most
// budgetMs + attemptTimeoutMs. Pure (fetch, sleep and clock are injectable) so it is unit-tested without a network.
// A rejected host can need longer than one gateway request should be held. So when the wait ends with every
// unsafe attempt answered by the edge, the 503 carries `still_waking: true` and the browser asks again (lib/wake.ts).

export const WAKE_BUDGET_MS = 90_000;
export const ATTEMPT_TIMEOUT_MS = 60_000;
/** Pause after the edge rejected a request (429/502/503). */
export const EDGE_PAUSE_MS = 15_000;
/** Pause before attempt n+1 after a timeout, a network error or an edge 504 (safe requests only). */
export const BACKOFF_MS = [1_000, 2_000, 4_000, 8_000];

const EDGE_STATUSES_SAFE = new Set([429, 502, 503, 504]);
const EDGE_STATUSES_UNSAFE = new Set([429, 502, 503]);

export type WakeOptions = {
  budgetMs?: number;
  attemptTimeoutMs?: number;
  backoffMs?: readonly number[];
  edgePauseMs?: number;
  fetchImpl?: (url: string, init: RequestInit) => Promise<Response>;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
  /** Called before each pause (attempt number that just failed, pause length, what came back); for logging only. */
  onRetry?: (attempt: number, delayMs: number, reason: string) => void;
};

export type WakeResult =
  | { ok: true; response: Response; attempts: number }
  /** No usable response: `timedOut` when the last attempt hit its timeout (the job may have started upstream). */
  | { ok: false; attempts: number; timedOut: boolean; lastStatus: number | null; lastEdge?: string };

export function isSafeMethod(method: string | undefined): boolean {
  const m = (method ?? "GET").toUpperCase();
  return m === "GET" || m === "HEAD";
}

/** True when the response is the host's own error page (the app never answered), not an app response. */
export function isEdgeResponse(response: Response, safe: boolean): boolean {
  const statuses = safe ? EDGE_STATUSES_SAFE : EDGE_STATUSES_UNSAFE;
  if (!statuses.has(response.status)) return false;
  if (response.headers.has("x-render-origin-server")) return false;
  if (response.headers.get("content-type")?.includes("application/json")) return false;
  return true;
}

/** Response metadata only (status, content type, host header names, start of the error page); never request data. */
async function describeEdge(response: Response): Promise<string> {
  const names = [...response.headers.keys()].filter((n) => /^(x-render|rndr|server$|cf-ray|retry-after)/.test(n));
  const picked = names.map((n) => `${n}=${(response.headers.get(n) ?? "").slice(0, 40)}`).join(" ");
  const text = await response.text().catch(() => "");
  const snippet = text.replace(/\s+/g, " ").slice(0, 160);
  return `edge ${response.status} ct=${response.headers.get("content-type") ?? "-"} ${picked} body="${snippet}"`;
}

/** Default retry log for the gateway routes: one line per pause, visible in `cf workers tail`. */
export function logWake(attempt: number, delayMs: number, reason: string): void {
  console.warn(`upstream_wake attempt=${attempt} next_in_ms=${delayMs} ${reason}`);
}

const defaultSleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * fetch() with cold-start retries. `init.body` must be reusable (a string or ArrayBuffer, not a stream), and
 * `init.signal` must not be set: each attempt gets its own timeout.
 */
export async function fetchWithWake(url: string, init: RequestInit, options: WakeOptions = {}): Promise<WakeResult> {
  const budgetMs = options.budgetMs ?? WAKE_BUDGET_MS;
  const attemptTimeoutMs = options.attemptTimeoutMs ?? ATTEMPT_TIMEOUT_MS;
  const backoff = options.backoffMs ?? BACKOFF_MS;
  const edgePauseMs = options.edgePauseMs ?? EDGE_PAUSE_MS;
  const fetchImpl = options.fetchImpl ?? ((u: string, i: RequestInit) => fetch(u, i));
  const sleep = options.sleep ?? defaultSleep;
  const now = options.now ?? Date.now;
  const safe = isSafeMethod(init.method);
  const started = now();

  let attempts = 0;
  for (;;) {
    attempts += 1;
    let retryReason: string;
    let lastStatus: number | null = null;
    let lastEdge: string | undefined;
    let timedOut = false;
    try {
      const response = await fetchImpl(url, { ...init, signal: AbortSignal.timeout(attemptTimeoutMs) });
      if (!isEdgeResponse(response, safe)) return { ok: true, response, attempts };
      lastStatus = response.status;
      retryReason = lastEdge = await describeEdge(response);
    } catch (error) {
      timedOut = error instanceof Error && (error.name === "TimeoutError" || error.name === "AbortError");
      // A request that may have reached the app is never sent twice unless it is safe to repeat.
      if (!safe) return { ok: false, attempts, timedOut, lastStatus: null };
      retryReason = timedOut ? "timeout" : "network error";
    }
    const rejected = lastStatus !== null && EDGE_STATUSES_UNSAFE.has(lastStatus);
    const delay = rejected ? edgePauseMs : (backoff[Math.min(attempts - 1, backoff.length - 1)] ?? 0);
    if (now() - started + delay > budgetMs) return { ok: false, attempts, timedOut, lastStatus, lastEdge };
    options.onRetry?.(attempts, delay, retryReason);
    await sleep(delay);
  }
}

/**
 * error.details for a wait that ended while the host's edge still answered for an app that was not up: the last
 * attempt (and, for unsafe methods, every attempt) got an edge 429/502/503, so the app never saw the request and the browser
 * may send it again. null when the last attempt timed out or could not connect (it may have reached the app).
 */
export function stillWakingDetails(
  result: Extract<WakeResult, { ok: false }>,
): { attempts: number; last_edge: string | null; still_waking: true } | null {
  if (result.lastStatus === null || result.timedOut) return null;
  return { attempts: result.attempts, last_edge: result.lastEdge ?? null, still_waking: true };
}
