import assert from "node:assert/strict";
import { test } from "node:test";
import { CLIENT_WAKE_PAUSE_MS } from "../wake.ts";
import { EDGE_QUIET_MS, WAKE_BUDGET_MS, fetchWithWake, isEdgeResponse, stillWakingDetails } from "./upstream-retry.ts";

// A Render edge page while the instance spins up: HTML, no x-render-origin-server.
const edge = (status: number) => () => new Response("<html>waking</html>", { status, headers: { "content-type": "text/html" } });
// Responses that came from the app (Render adds x-render-origin-server; the app's errors are JSON with a request_id).
const app = (status: number, body: unknown = { ok: true }) => () =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "x-render-origin-server": "uvicorn", "x-request-id": "abc" },
  });
const timeout = () => () => {
  throw new DOMException("The operation was aborted due to timeout", "TimeoutError");
};
const networkDown = () => () => {
  throw new TypeError("fetch failed");
};

/** Scripted upstream + fake clock: sleeping advances time, a call takes `callMs`. */
function harness(script: Array<() => Response>, options: { callMs?: number; fallback?: () => Response } = {}) {
  let clock = 0;
  const calls: Array<{ method: string; body: unknown; at: number }> = [];
  const slept: number[] = [];
  return {
    calls,
    slept,
    elapsed: () => clock,
    opts: {
      now: () => clock,
      sleep: async (ms: number) => {
        slept.push(ms);
        clock += ms;
      },
      fetchImpl: async (_url: string, init: RequestInit) => {
        calls.push({ method: init.method ?? "GET", body: init.body, at: clock });
        assert.ok(init.signal, "every attempt carries its own timeout signal");
        clock += options.callMs ?? 0;
        const step = script[calls.length - 1] ?? options.fallback;
        if (!step) throw new Error(`unexpected call #${calls.length}`);
        return step();
      },
    },
  };
}

test("GET: an edge 502 or 429, one quiet pause, then 200 on the 2nd attempt", async () => {
  for (const status of [502, 503, 429]) {
    const h = harness([edge(status), app(200)]);
    const r = await fetchWithWake("https://api/x", { method: "GET" }, h.opts);
    assert.equal(r.ok && r.response.status, 200, String(status));
    assert.equal(h.calls.length, 2);
    assert.deepEqual(h.slept, [EDGE_QUIET_MS]);
  }
});

test("GET: attempt timeout, then 200 succeeds on the 2nd attempt", async () => {
  const h = harness([timeout(), app(200)]);
  const r = await fetchWithWake("https://api/x", {}, h.opts);
  assert.equal(r.ok && r.response.status, 200);
  assert.equal(h.calls.length, 2);
  assert.deepEqual(h.slept, [1_000]);
});

test("GET: network error and edge 503/504 are retried", async () => {
  const h = harness([networkDown(), edge(504), edge(503), app(200)]);
  const r = await fetchWithWake("https://api/x", { method: "GET" }, h.opts);
  assert.equal(r.ok && r.response.status, 200);
  assert.equal(h.calls.length, 4);
  assert.deepEqual(h.slept, [1_000, 2_000, EDGE_QUIET_MS]);
});

test("a host that rejects while asked too often: one quiet pause, then the held request boots it (2027-01-02)", async () => {
  // Rejects at once when the previous request was < 60 s ago or it was not ready; else holds the request ~39 s.
  let clock = 0;
  const calls: number[] = [];
  const r = await fetchWithWake("https://api/x", { method: "GET" }, {
    now: () => clock,
    sleep: async (ms) => void (clock += ms),
    fetchImpl: async () => {
      const last = calls.at(-1);
      calls.push(clock);
      if (last === undefined || clock - last < 60_000) return edge(502)();
      clock += 38_600;
      return app(200)();
    },
  });
  assert.equal(r.ok && r.response.status, 200);
  assert.deepEqual(calls, [0, 65_000]);
  assert.equal(clock, 103_600);
});

test("the browser keeps the same quiet time between its requests as the gateway", () => {
  assert.equal(CLIENT_WAKE_PAUSE_MS, EDGE_QUIET_MS);
});

test("never retried: 401, 403, 404, the app's own 429 and app-generated 500/502/503 (JSON with request_id)", async () => {
  for (const make of [app(401), app(403), app(404), app(429), app(500, { error: { code: "internal", request_id: "r1" } })]) {
    const h = harness([make]);
    const r = await fetchWithWake("https://api/x", { method: "GET" }, h.opts);
    assert.equal(r.ok, true);
    assert.equal(h.calls.length, 1);
    assert.deepEqual(h.slept, []);
  }
  // Even a 502/503 is the app's own answer when it carries Render's origin header or is JSON.
  for (const status of [502, 503, 504]) {
    const h = harness([app(status, { error: { code: "upstream", request_id: "r2" } })]);
    const r = await fetchWithWake("https://api/x", { method: "POST", body: "{}" }, h.opts);
    assert.equal(r.ok && r.response.status, status);
    assert.equal(h.calls.length, 1, String(status));
  }
  const jsonNoOrigin = () =>
    new Response('{"error":{"request_id":"r3"}}', { status: 503, headers: { "content-type": "application/json" } });
  const h = harness([jsonNoOrigin]);
  await fetchWithWake("https://api/x", {}, h.opts);
  assert.equal(h.calls.length, 1);
});

test("plain 4xx/500 without the origin header (e.g. local dev) are not retried either", async () => {
  for (const status of [400, 401, 403, 500]) {
    const h = harness([edge(status)]);
    const r = await fetchWithWake("https://api/x", { method: "GET" }, h.opts);
    assert.equal(r.ok && r.response.status, status);
    assert.equal(h.calls.length, 1);
  }
});

test("POST (session creation, upload, solve): an edge 502/503/429 resends the same body once, after the quiet pause", async () => {
  for (const status of [502, 503, 429]) {
    const h = harness([edge(status), app(201)]);
    const body = JSON.stringify({ turnstile_token: "t" });
    const r = await fetchWithWake("https://api/auth/guest", { method: "POST", body }, h.opts);
    assert.equal(r.ok && r.response.status, 201);
    assert.deepEqual(h.calls, [{ method: "POST", body, at: 0 }, { method: "POST", body, at: EDGE_QUIET_MS }]);
  }
});

test("POST: the app's own 429 (JSON, e.g. a rate limit) passes through and is never resent", async () => {
  const h = harness([app(429, { error: { code: "rate_limited", request_id: "r" } })]);
  const r = await fetchWithWake("https://api/x", { method: "POST", body: "{}" }, h.opts);
  assert.equal(r.ok && r.response.status, 429);
  assert.equal(h.calls.length, 1);
});

test("POST: a timeout, a dropped connection or a 504 may have reached the app, so exactly 1 attempt", async () => {
  for (const [make, timedOut] of [[timeout(), true], [networkDown(), false]] as const) {
    const h = harness([make]);
    const r = await fetchWithWake("https://api/x", { method: "POST", body: "{}" }, h.opts);
    assert.equal(r.ok, false);
    assert.equal(!r.ok && r.timedOut, timedOut);
    assert.equal(!r.ok && r.lastStatus, null);
    assert.equal(h.calls.length, 1);
  }
  const h = harness([edge(504)]);
  const r = await fetchWithWake("https://api/x", { method: "POST", body: "{}" }, h.opts);
  assert.equal(r.ok && r.response.status, 504);
  assert.equal(h.calls.length, 1);
});

test("POST: edge 502 then timeout stops at 2 attempts (the second may have reached the app)", async () => {
  const h = harness([edge(502), timeout()]);
  const r = await fetchWithWake("https://api/x", { method: "PATCH", body: "{}" }, h.opts);
  assert.equal(r.ok, false);
  assert.equal(h.calls.length, 2);
});

test("bounded: a host that never wakes gets exactly 2 attempts and one quiet pause (budget 90 s)", async () => {
  for (const method of ["GET", "POST"]) {
    for (const status of [502, 429]) {
      const h = harness([], { fallback: edge(status) });
      const r = await fetchWithWake("https://api/x", { method, body: method === "POST" ? "{}" : undefined }, h.opts);
      assert.equal(r.ok, false);
      assert.equal(!r.ok && r.lastStatus, status);
      assert.equal(!r.ok && r.timedOut, false);
      assert.equal(h.calls.length, 2, method);
      assert.deepEqual(h.slept, [EDGE_QUIET_MS]);
      assert.ok(h.elapsed() <= WAKE_BUDGET_MS);
      assert.equal(!r.ok && stillWakingDetails(r)?.still_waking, true);
    }
  }
});

test("bounded with slow attempts: no new attempt starts after the budget; total ≤ budget + one attempt", async () => {
  // Every attempt hangs to its 60 s timeout: t=0 → 60 s, pause 1 s, t=61 → 121 s, then 2 s more would pass 90 s: stop.
  let clock = 0;
  const starts: number[] = [];
  const r = await fetchWithWake("https://api/x", { method: "GET" }, {
    now: () => clock,
    sleep: async (ms) => void (clock += ms),
    fetchImpl: async () => {
      starts.push(clock);
      clock += 60_000;
      throw new DOMException("timeout", "TimeoutError");
    },
  });
  assert.equal(r.ok, false);
  assert.equal(!r.ok && r.timedOut, true);
  assert.deepEqual(starts, [0, 61_000]);
  assert.equal(clock, 121_000);
  assert.ok(clock <= WAKE_BUDGET_MS + 60_000);
});

test("isEdgeResponse: only host pages without the origin header and not JSON", () => {
  assert.equal(isEdgeResponse(edge(502)(), false), true);
  assert.equal(isEdgeResponse(edge(503)(), false), true);
  assert.equal(isEdgeResponse(edge(429)(), false), true);
  assert.equal(isEdgeResponse(app(429)(), true), false);
  assert.equal(isEdgeResponse(edge(504)(), false), false);
  assert.equal(isEdgeResponse(edge(504)(), true), true);
  assert.equal(isEdgeResponse(edge(500)(), true), false);
  assert.equal(isEdgeResponse(app(502)(), true), false);
  assert.equal(isEdgeResponse(new Response("", { status: 502, headers: { "x-render-origin-server": "uvicorn" } }), true), false);
});

test("an exhausted wait reports what the host's edge last answered (metadata and page start only)", async () => {
  const page = () =>
    new Response("<html>\n  <title>Service waking</title> please wait</html>", {
      status: 502,
      headers: { "content-type": "text/html", server: "cloudflare", "rndr-id": "abc-123", "set-cookie": "s=secret" },
    });
  const h = harness([], { fallback: page });
  const r = await fetchWithWake("https://api/x", { method: "GET" }, h.opts);
  assert.equal(r.ok, false);
  const edge = !r.ok ? r.lastEdge ?? "" : "";
  assert.match(edge, /^edge 502 ct=text\/html /);
  assert.match(edge, /rndr-id=abc-123/);
  assert.match(edge, /server=cloudflare/);
  assert.match(edge, /body="<html> <title>Service waking<\/title> please wait<\/html>"/);
  assert.doesNotMatch(edge, /secret/);
});

/** Fake clock where call n takes durations[n] ms (the last value repeats). */
function timedHarness(script: Array<() => Response>, durations: number[], fallback?: () => Response) {
  let clock = 0;
  const starts: number[] = [];
  const bodies: unknown[] = [];
  const slept: number[] = [];
  return {
    starts,
    bodies,
    slept,
    elapsed: () => clock,
    opts: {
      now: () => clock,
      sleep: async (ms: number) => {
        slept.push(ms);
        clock += ms;
      },
      fetchImpl: async (_url: string, init: RequestInit) => {
        starts.push(clock);
        bodies.push(init.body);
        clock += durations[Math.min(starts.length - 1, durations.length - 1)] ?? 0;
        const step = script[starts.length - 1] ?? fallback;
        if (!step) throw new Error(`unexpected call #${starts.length}`);
        return step();
      },
    },
  };
}

test("an edge 503 held ~83 s leaves no room for a quiet pause: 1 attempt, marked still_waking for the browser", async () => {
  for (const method of ["GET", "POST"]) {
    const h = timedHarness([edge(503)], [83_000]);
    const r = await fetchWithWake("https://api/x", { method, body: method === "POST" ? "{}" : undefined }, h.opts);
    assert.equal(r.ok, false);
    assert.deepEqual(h.starts, [0]);
    assert.equal(!r.ok && stillWakingDetails(r)?.still_waking, true);
  }
});

test("fast edge 502s (~0.3 s) end the request after ~66 s, marked still_waking", async () => {
  const h = timedHarness([], [300], edge(502));
  const r = await fetchWithWake("https://api/x", { method: "GET" }, h.opts);
  assert.equal(r.ok, false);
  assert.equal(h.elapsed(), 65_600);
  assert.deepEqual(!r.ok && stillWakingDetails(r), { attempts: 2, last_edge: (!r.ok && r.lastEdge) || null, still_waking: true });
});

test("stillWakingDetails: only when the edge answered last; never after a timeout or a dropped connection", () => {
  assert.deepEqual(stillWakingDetails({ ok: false, attempts: 14, timedOut: false, lastStatus: 502, lastEdge: "edge 502" }),
    { attempts: 14, last_edge: "edge 502", still_waking: true });
  assert.equal(stillWakingDetails({ ok: false, attempts: 1, timedOut: true, lastStatus: null }), null);
  assert.equal(stillWakingDetails({ ok: false, attempts: 2, timedOut: false, lastStatus: null }), null);
});
