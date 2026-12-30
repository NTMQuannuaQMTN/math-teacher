import assert from "node:assert/strict";
import { test } from "node:test";
import { WAKE_BUDGET_MS, fetchWithWake, isEdgeResponse, stillWakingDetails } from "./upstream-retry.ts";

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

test("GET: edge 502, 502, then 200 succeeds on the 3rd attempt after 1 s + 2 s", async () => {
  const h = harness([edge(502), edge(502), app(200)]);
  const r = await fetchWithWake("https://api/x", { method: "GET" }, h.opts);
  assert.equal(r.ok, true);
  assert.equal(r.ok && r.response.status, 200);
  assert.equal(r.attempts, 3);
  assert.equal(h.calls.length, 3);
  assert.deepEqual(h.slept, [1_000, 2_000]);
});

test("GET: attempt timeout, then 200 succeeds on the 2nd attempt", async () => {
  const h = harness([timeout(), app(200)]);
  const r = await fetchWithWake("https://api/x", {}, h.opts);
  assert.equal(r.ok && r.response.status, 200);
  assert.equal(h.calls.length, 2);
  assert.deepEqual(h.slept, [1_000]);
});

test("GET: network error and edge 503/504 are retried", async () => {
  const h = harness([networkDown(), edge(503), edge(504), app(200)]);
  const r = await fetchWithWake("https://api/x", { method: "GET" }, h.opts);
  assert.equal(r.ok && r.response.status, 200);
  assert.equal(h.calls.length, 4);
});

test("a ~60 s cold start succeeds without a user retry: 11 attempts, first success at t = 63 s", async () => {
  let clock = 0;
  const calls: number[] = [];
  const r = await fetchWithWake("https://api/x", { method: "GET" }, {
    now: () => clock,
    sleep: async (ms) => void (clock += ms),
    fetchImpl: async () => {
      calls.push(clock);
      return clock >= 60_000 ? app(200)() : edge(502)();
    },
  });
  assert.equal(r.ok && r.response.status, 200);
  assert.deepEqual(calls, [0, 1_000, 3_000, 7_000, 15_000, 23_000, 31_000, 39_000, 47_000, 55_000, 63_000]);
});

test("never retried: 401, 403, 404, 429 and app-generated 500/502/503 (JSON with request_id)", async () => {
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

test("POST (session creation, upload, solve): edge 502, 502, 200 resends the same body, 3 attempts", async () => {
  const h = harness([edge(502), edge(503), app(201)]);
  const body = JSON.stringify({ turnstile_token: "t" });
  const r = await fetchWithWake("https://api/auth/guest", { method: "POST", body }, h.opts);
  assert.equal(r.ok && r.response.status, 201);
  assert.equal(h.calls.length, 3);
  for (const call of h.calls) {
    assert.equal(call.method, "POST");
    assert.equal(call.body, body);
  }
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

test("bounded: a host that never wakes gets exactly 14 attempts and 87 s of waiting (budget 90 s)", async () => {
  for (const method of ["GET", "POST"]) {
    const h = harness([], { fallback: edge(502) });
    const r = await fetchWithWake("https://api/x", { method, body: method === "POST" ? "{}" : undefined }, h.opts);
    assert.equal(r.ok, false);
    assert.equal(!r.ok && r.lastStatus, 502);
    assert.equal(!r.ok && r.timedOut, false);
    assert.equal(r.attempts, 14, method);
    assert.equal(h.calls.length, 14);
    assert.deepEqual(h.slept, [1_000, 2_000, 4_000, 8_000, 8_000, 8_000, 8_000, 8_000, 8_000, 8_000, 8_000, 8_000, 8_000]);
    assert.equal(h.elapsed(), 87_000);
    assert.ok(h.elapsed() <= WAKE_BUDGET_MS && h.elapsed() >= 75_000);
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

test("an edge 503 held ~83 s is still followed by retries: GET and session POST succeed on attempt 2", async () => {
  for (const init of [{ method: "GET" }, { method: "POST", body: JSON.stringify({ turnstile_token: "t" }) }]) {
    const h = timedHarness([edge(503), app(init.method === "GET" ? 200 : 201)], [83_000, 300]);
    const r = await fetchWithWake("https://api/x", init, h.opts);
    assert.equal(r.ok, true, init.method);
    assert.equal(r.ok && r.response.status, init.method === "GET" ? 200 : 201);
    assert.equal(r.attempts, 2);
    assert.deepEqual(h.starts, [0, 84_000]);
    assert.deepEqual(h.slept, [1_000]);
    assert.deepEqual(h.bodies, [init.body, init.body]);
  }
});

test("after an ~83 s edge 503 the wait still makes 2 more attempts (84 s, 86.3 s) before the 90 s budget", async () => {
  for (const method of ["GET", "POST"]) {
    const h = timedHarness([edge(503), edge(502), app(200)], [83_000, 300]);
    const r = await fetchWithWake("https://api/x", { method, body: method === "POST" ? "{}" : undefined }, h.opts);
    assert.equal(r.ok && r.response.status, 200, method);
    assert.deepEqual(h.starts, [0, 84_000, 86_300]);
  }
});

test("the 2026-12-30 13:46Z miss: fast edge 502s (~0.3 s) stop at 13 attempts after ~83 s, marked still_waking", async () => {
  // Pauses 1+2+4+8×9 = 79 s plus 13 × 0.3 s = 82.9 s; one more 8 s pause would pass 90 s. Live: 503 after 82.8 s.
  const h = timedHarness([], [300], edge(502));
  const r = await fetchWithWake("https://api/x", { method: "GET" }, h.opts);
  assert.equal(r.ok, false);
  assert.equal(r.attempts, 13);
  assert.equal(h.elapsed(), 82_900);
  assert.deepEqual(!r.ok && stillWakingDetails(r), { attempts: 13, last_edge: (!r.ok && r.lastEdge) || null, still_waking: true });
});

test("stillWakingDetails: only when the edge answered last; never after a timeout or a dropped connection", () => {
  assert.deepEqual(stillWakingDetails({ ok: false, attempts: 14, timedOut: false, lastStatus: 502, lastEdge: "edge 502" }),
    { attempts: 14, last_edge: "edge 502", still_waking: true });
  assert.equal(stillWakingDetails({ ok: false, attempts: 1, timedOut: true, lastStatus: null }), null);
  assert.equal(stillWakingDetails({ ok: false, attempts: 2, timedOut: false, lastStatus: null }), null);
});
