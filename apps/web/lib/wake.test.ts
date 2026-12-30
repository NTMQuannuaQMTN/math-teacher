import assert from "node:assert/strict";
import { test } from "node:test";
import { CLIENT_WAKE_MS, isStillWaking, prewarm, untilAwake } from "./wake.ts";

// What lib/api.ts parse() throws for gateway errors (same shape as ApiError: status, code, details).
class GatewayError extends Error {
  status: number;
  code: string;
  details: unknown;
  constructor(status: number, code: string, details: unknown = null) {
    super(code);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}
const waking = () => new GatewayError(503, "service_unavailable", { attempts: 13, last_edge: "edge 502", still_waking: true });

/**
 * A gateway on a fake clock: each call takes `ms` and then answers with the scripted outcome. Records what the
 * browser sent, so a POST can be checked to resend the identical body (the same Turnstile token).
 */
function gateway(script: Array<{ ms: number; fail?: () => Error; value?: unknown }>) {
  let clock = 0;
  const starts: number[] = [];
  const sent: string[] = [];
  const slept: number[] = [];
  return {
    starts,
    sent,
    slept,
    elapsed: () => clock,
    opts: { now: () => clock, sleep: async (ms: number) => void (slept.push(ms), (clock += ms)) },
    call(body: string) {
      return async () => {
        const step = script[starts.length] ?? script[script.length - 1];
        if (!step) throw new Error("empty script");
        starts.push(clock);
        sent.push(body);
        clock += step.ms;
        if (step.fail) throw step.fail();
        return step.value;
      };
    },
  };
}

test("GET (documents / session check): gateway gives up after ~83 s still waking, the 2nd request gets 200", async () => {
  const g = gateway([{ ms: 82_900, fail: waking }, { ms: 400, value: { authenticated: true } }]);
  const r = await untilAwake(g.call("GET /api/session"), g.opts);
  assert.deepEqual(r, { authenticated: true });
  assert.deepEqual(g.starts, [0, 84_900]);
  assert.deepEqual(g.slept, [2_000]);
});

test("session POST: the same Turnstile token is resent only after a still-waking 503; 2nd request creates it", async () => {
  const body = JSON.stringify({ turnstileToken: "tok-1" });
  const g = gateway([{ ms: 82_900, fail: waking }, { ms: 600, value: "created" }]);
  assert.equal(await untilAwake(g.call(body), g.opts), "created");
  assert.equal(g.starts.length, 2);
  assert.deepEqual(g.sent, [body, body]);
});

test("at least two more requests after a long still-waking wait: success on the 3rd at t = 171.8 s", async () => {
  const g = gateway([{ ms: 84_900, fail: waking }, { ms: 82_900, fail: waking }, { ms: 300, value: "ok" }]);
  assert.equal(await untilAwake(g.call("POST"), g.opts), "ok");
  assert.deepEqual(g.starts, [0, 86_900, 171_800]);
});

test("bounded: an API that never wakes gets 3 requests, none started after 190 s; the last attempt starts < 300 s", async () => {
  // Each gateway request is the full ~88 s of edge replies (budget 90 s). Starts 0, 90 s, 180 s; 268 + 2 > 190: stop.
  const g = gateway([{ ms: 88_000, fail: waking }]);
  await assert.rejects(untilAwake(g.call("POST"), g.opts), (e: unknown) => isStillWaking(e));
  assert.deepEqual(g.starts, [0, 90_000, 180_000]);
  assert.ok(g.starts.every((t) => t <= CLIENT_WAKE_MS));
  assert.equal(g.elapsed(), 268_000);
  // The gateway starts no attempt more than 90 s into a request, so the token is last offered at ≤ 180 + 90 s.
  assert.ok((g.starts.at(-1) ?? Infinity) + 90_000 < 300_000);
});

test("never resent: app errors, 4xx, 429, a 503 without still_waking (edge 504 / app 5xx), unreachable, offline", async () => {
  const cases = [
    () => new GatewayError(503, "service_unavailable", { attempts: 2, last_edge: "edge 503" }),
    () => new GatewayError(503, "service_unavailable", null),
    () => new GatewayError(502, "api_unreachable"),
    () => new GatewayError(0, "network_error"),
    () => new GatewayError(429, "rate_limited", { still_waking: true }),
    () => new GatewayError(401, "unauthorized"),
    () => new GatewayError(403, "feature_disabled"),
    () => new GatewayError(400, "turnstile_failed"),
    () => new TypeError("Failed to fetch"),
  ];
  for (const fail of cases) {
    const g = gateway([{ ms: 1_000, fail }]);
    await assert.rejects(untilAwake(g.call("POST"), g.opts));
    assert.equal(g.starts.length, 1, String(fail()));
    assert.deepEqual(g.slept, []);
  }
});

test("success on the first request: exactly 1 call, no pause", async () => {
  const g = gateway([{ ms: 400, value: 7 }]);
  assert.equal(await untilAwake(g.call("GET"), g.opts), 7);
  assert.equal(g.starts.length, 1);
  assert.deepEqual(g.slept, []);
});

test("isStillWaking: only the gateway's 503 service_unavailable with details.still_waking === true", () => {
  assert.equal(isStillWaking(waking()), true);
  assert.equal(isStillWaking({ status: 503, code: "service_unavailable", details: { still_waking: "true" } }), false);
  assert.equal(isStillWaking({ status: 502, code: "service_unavailable", details: { still_waking: true } }), false);
  assert.equal(isStillWaking(null), false);
  assert.equal(isStillWaking("service_unavailable"), false);
});

test("prewarm: one GET /api/wake per page load, without cookies; a failure is swallowed", async () => {
  const calls: Array<{ url: string; init: RequestInit }> = [];
  const fake = async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    throw new TypeError("offline");
  };
  prewarm(fake);
  prewarm(fake);
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(calls.length, 1);
  assert.equal(calls[0]?.url, "/api/wake");
  assert.equal(calls[0]?.init.credentials, "omit");
  assert.equal(calls[0]?.init.method, undefined);
});
