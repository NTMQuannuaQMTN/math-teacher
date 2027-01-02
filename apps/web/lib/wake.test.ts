import assert from "node:assert/strict";
import { test } from "node:test";
import { CLIENT_WAKE_MS, createPrewarm, isStillWaking, startGate, untilAwake } from "./wake.ts";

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
const waking = () => new GatewayError(503, "service_unavailable", { attempts: 2, last_edge: "edge 502", still_waking: true });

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

test("GET (documents / session check): gateway gives up after ~66 s still waking, the 2nd request gets 200", async () => {
  const g = gateway([{ ms: 65_600, fail: waking }, { ms: 400, value: { authenticated: true } }]);
  const r = await untilAwake(g.call("GET /api/session"), g.opts);
  assert.deepEqual(r, { authenticated: true });
  assert.deepEqual(g.starts, [0, 130_600]);
  assert.deepEqual(g.slept, [65_000]);
});

test("session POST: the same Turnstile token is resent only after a still-waking 503; 2nd request creates it", async () => {
  const body = JSON.stringify({ turnstileToken: "tok-1" });
  const g = gateway([{ ms: 65_600, fail: waking }, { ms: 600, value: "created" }]);
  assert.equal(await untilAwake(g.call(body), g.opts), "created");
  assert.equal(g.starts.length, 2);
  assert.deepEqual(g.sent, [body, body]);
});

test("a request that outlasts the gateway's first wait: the 2nd one can still be held ~40 s inside the token's life", async () => {
  const g = gateway([{ ms: 65_600, fail: waking }, { ms: 65_300 + 40_000, value: "ok" }]);
  assert.equal(await untilAwake(g.call("POST"), g.opts), "ok");
  assert.deepEqual(g.starts, [0, 130_600]);
  assert.ok(g.elapsed() < 300_000);
});

test("bounded: an API that never wakes gets 2 requests, none started after 190 s; the last attempt starts < 300 s", async () => {
  // Each gateway request is 2 rejections around its quiet pause (~66 s). Starts 0, 130.6 s; 196.2 + 65 > 190: stop.
  const g = gateway([{ ms: 65_600, fail: waking }]);
  await assert.rejects(untilAwake(g.call("POST"), g.opts), (e: unknown) => isStillWaking(e));
  assert.deepEqual(g.starts, [0, 130_600]);
  assert.ok(g.starts.every((t) => t <= CLIENT_WAKE_MS));
  assert.equal(g.elapsed(), 196_200);
  // The gateway starts no attempt more than 90 s into a request, so the token is last offered at ≤ 190 + 90 s.
  assert.ok(CLIENT_WAKE_MS + 90_000 < 300_000);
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
  const prewarm = createPrewarm(fake);
  prewarm();
  prewarm();
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(calls.length, 1);
  assert.equal(calls[0]?.url, "/api/wake");
  assert.equal(calls[0]?.init.credentials, "omit");
  assert.equal(calls[0]?.init.method, undefined);
});

/** A visitor on a fake clock: the gate mounts at t = 0; `passChallenge` is the Turnstile callback with its token. */
function visit(visitor: { hasSessionCookie: boolean; turnstileSiteKey: string }, wake: () => Promise<unknown>,
  session: Array<{ ms: number; fail?: () => Error; value?: unknown }> = [{ ms: 400, value: "created" }]) {
  let clock = 0;
  const log: string[] = [];
  const g = gateway(session);
  const post = (token: string | null) => {
    log.push(`${clock} session POST ${token}`);
    return untilAwake(g.call(JSON.stringify({ turnstileToken: token })), g.opts);
  };
  const prewarm = createPrewarm((url, init) => {
    log.push(`${clock} ${init.method ?? "GET"} ${url}`);
    return wake();
  });
  const mount = () => startGate(visitor, {
    prewarm,
    check: () => void log.push(`${clock} session check`),
    createWithoutToken: () => void post(null),
  });
  return {
    log,
    posts: g.sent,
    mount,
    passChallenge(atMs: number, token: string) {
      clock = atMs;
      log.push(`${clock} challenge passed`);
      return post(token);
    },
  };
}
const newVisitor = { hasSessionCookie: false, turnstileSiteKey: "site-key" };

test("gate mount: the wake goes out before the challenge is passed; then exactly one session POST", async () => {
  const v = visit(newVisitor, () => new Promise(() => undefined)); // the wake never answers: nothing waits for it
  v.mount();
  assert.deepEqual(v.log, ["0 GET /api/wake"]);
  assert.equal(await v.passChallenge(6_000, "tok-1"), "created");
  assert.deepEqual(v.log, ["0 GET /api/wake", "6000 challenge passed", "6000 session POST tok-1"]);
  assert.deepEqual(v.posts, [JSON.stringify({ turnstileToken: "tok-1" })]);
});

test("gate mount: a second mount, a 429 or a failed wake adds no wake and no session POST", async () => {
  for (const wake of [async () => new Response(null, { status: 429 }), async () => { throw new TypeError("offline"); }]) {
    const v = visit(newVisitor, wake);
    v.mount();
    v.mount();
    await new Promise((resolve) => setTimeout(resolve, 0));
    assert.deepEqual(v.log, ["0 GET /api/wake"]);
    await v.passChallenge(3_000, "tok-1");
    assert.equal(v.posts.length, 1);
    assert.equal(v.log.filter((l) => l.includes("/api/wake")).length, 1);
  }
});

test("gate mount: after the wake, a still-waking session POST is still resent with the same token", async () => {
  const v = visit(newVisitor, async () => undefined, [{ ms: 65_600, fail: waking }, { ms: 400, value: "created" }]);
  v.mount();
  assert.equal(await v.passChallenge(5_000, "tok-1"), "created");
  assert.deepEqual(v.posts, Array(2).fill(JSON.stringify({ turnstileToken: "tok-1" })));
  assert.equal(v.log.filter((l) => l.includes("/api/wake")).length, 1);
});

test("gate mount: a returning visitor only gets the session check; without a site key the session is created", () => {
  const returning = visit({ hasSessionCookie: true, turnstileSiteKey: "site-key" }, async () => undefined);
  returning.mount();
  assert.deepEqual(returning.log, ["0 session check"]);
  const dev = visit({ hasSessionCookie: false, turnstileSiteKey: "" }, async () => undefined);
  dev.mount();
  assert.deepEqual(dev.log, ["0 GET /api/wake", "0 session POST null"]);
});
