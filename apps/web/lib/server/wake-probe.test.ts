import assert from "node:assert/strict";
import { test } from "node:test";
import { WAKE_PAUSE_DEFAULT_MS, WAKE_PAUSE_MAX_MS, createWakeProbe } from "./wake-probe.ts";

const ORIGIN = "https://api.example.test";

/** A probe on a fake clock against scripted upstream answers. */
function setup(answer: () => Response | Error) {
  const s = { clock: Date.UTC(2026, 0, 1), calls: [] as Array<{ url: string; init: RequestInit }> };
  const probe = createWakeProbe({
    now: () => s.clock,
    fetchImpl: async (url, init) => {
      s.calls.push({ url, init });
      const a = answer();
      if (a instanceof Error) throw a;
      return a;
    },
  });
  return { s, probe: () => probe(ORIGIN) };
}
const limited = (retryAfter?: string) => () =>
  new Response("slow down", { status: 429, headers: retryAfter ? { "retry-after": retryAfter } : {} });

test("one bare GET /health: no headers, cookies, body or credentials", async () => {
  const { s, probe } = setup(() => new Response("{}", { status: 200 }));
  assert.deepEqual(await probe(), { awake: true, retryAfterMs: null });
  assert.equal(s.calls.length, 1);
  assert.equal(s.calls[0]?.url, `${ORIGIN}/health`);
  assert.deepEqual(Object.keys(s.calls[0]?.init ?? {}).sort(), ["cache", "redirect", "signal"]);
});

test("a sleeping, unreachable or slow host: not awake, one call, no pause for the next page load", async () => {
  for (const answer of [() => new Response("Bad gateway", { status: 502 }), () => new TypeError("connect failed")]) {
    const { s, probe } = setup(answer);
    assert.deepEqual(await probe(), { awake: false, retryAfterMs: null });
    assert.equal(s.calls.length, 1);
    await probe();
    assert.equal(s.calls.length, 2);
  }
});

test("429: nothing is sent until Retry-After has passed, then one probe again", async () => {
  const { s, probe } = setup(limited("20"));
  assert.deepEqual(await probe(), { awake: false, retryAfterMs: 20_000 });
  s.clock += 19_000;
  assert.deepEqual(await probe(), { awake: false, retryAfterMs: 1_000 });
  assert.equal(s.calls.length, 1);
  s.clock += 1_000;
  await probe();
  assert.equal(s.calls.length, 2);
});

test("429 pause: an HTTP date is read; missing, zero or unreadable uses the default; a long one is capped", async () => {
  const date = new Date(Date.UTC(2026, 0, 1) + 45_000).toUTCString();
  const cases: Array<[string | undefined, number]> = [
    [date, 45_000],
    [undefined, WAKE_PAUSE_DEFAULT_MS],
    ["0", WAKE_PAUSE_DEFAULT_MS],
    ["soon", WAKE_PAUSE_DEFAULT_MS],
    ["86400", WAKE_PAUSE_MAX_MS],
  ];
  for (const [header, expected] of cases) {
    assert.equal((await setup(limited(header)).probe()).retryAfterMs, expected, String(header));
  }
});
