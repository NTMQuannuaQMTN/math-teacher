import assert from "node:assert/strict";
import { test } from "node:test";
import { WAKE_INTERVAL_MS, WAKE_PER_CLIENT_PER_DAY, WAKE_PER_DAY, createWakeLimit } from "./wake-limit.ts";
import { createWakeProbe } from "./wake-probe.ts";

const DAY_MS = 24 * 3_600_000;
const START = Date.UTC(2026, 0, 1);

class MemoryStore {
  data = new Map<string, string>();
  gets = 0;
  puts = 0;
  failing: "get" | "put" | null = null;
  async get(key: string) {
    this.gets += 1;
    if (this.failing === "get") throw new Error("KV down");
    return this.data.get(key) ?? null;
  }
  async put(key: string, value: string) {
    this.puts += 1;
    if (this.failing === "put") throw new Error("KV down");
    this.data.set(key, value);
  }
}

/** /api/wake as the route wires it: isolates with their own memory, one KV store, one host, one clock. */
function setup(store: MemoryStore | null, status = 200) {
  const s = { clock: START, upstream: [] as RequestInit[], status };
  const isolate = () => {
    const limit = createWakeLimit(async () => store, () => s.clock);
    const probe = createWakeProbe({
      now: () => s.clock,
      fetchImpl: async (_url, init) => {
        s.upstream.push(init);
        return new Response("", { status: s.status });
      },
    });
    return (client = "ip-1") => probe("https://api.example.test", () => limit(client));
  };
  return { s, isolate };
}

test("normal wake: the first visitor reaches the host once, with nothing of the visitor's request", async () => {
  for (const store of [new MemoryStore(), null]) {
    const { s, isolate } = setup(store);
    assert.deepEqual(await isolate()("203.0.113.7"), { awake: true, retryAfterMs: null });
    assert.equal(s.upstream.length, 1);
    assert.equal(s.upstream[0]?.headers, undefined);
    assert.ok(![...(store?.data.entries() ?? [])].flat().join().includes("203.0.113.7"), "addresses are not stored");
  }
});

test("normal wake: a sleeping host is woken again for the next visitor after the interval", async () => {
  const { s, isolate } = setup(new MemoryStore(), 502);
  const wake = isolate();
  assert.deepEqual(await wake("a"), { awake: false, retryAfterMs: null });
  s.clock += WAKE_INTERVAL_MS;
  assert.deepEqual(await wake("b"), { awake: false, retryAfterMs: null });
  assert.equal(s.upstream.length, 2);
});

test("flood: 200 concurrent requests reach the host once and cost one KV read and one write", async () => {
  const store = new MemoryStore();
  const { s, isolate } = setup(store);
  const wake = isolate();
  const results = await Promise.all(Array.from({ length: 200 }, (_, i) => wake(`ip-${i}`)));
  assert.equal(results.filter((r) => r.retryAfterMs === null).length, 1);
  assert.equal(results.filter((r) => r.retryAfterMs === WAKE_INTERVAL_MS).length, 199);
  assert.deepEqual([s.upstream.length, store.gets, store.puts], [1, 1, 1]);
});

test("the interval is shared with a fresh isolate through KV", async () => {
  const { s, isolate } = setup(new MemoryStore());
  await isolate()("a");
  s.clock += 60_000;
  assert.deepEqual(await isolate()("b"), { awake: false, retryAfterMs: WAKE_INTERVAL_MS - 60_000 });
  assert.equal(s.upstream.length, 1);
});

test("keep-awake loop: every 14 min from new addresses and new isolates stops at the daily cap; next day it works", async () => {
  const { s, isolate } = setup(new MemoryStore());
  for (let i = 0; s.clock < START + DAY_MS; i++, s.clock += 14 * 60_000) await isolate()(`ip-${i}`);
  assert.equal(s.upstream.length, WAKE_PER_DAY); // of 103 requests
  s.clock = START + DAY_MS - 1_000;
  assert.deepEqual(await isolate()("new"), { awake: false, retryAfterMs: 1_000 });
  s.clock = START + DAY_MS;
  assert.equal((await isolate()("new")).retryAfterMs, null);
  assert.equal(s.upstream.length, WAKE_PER_DAY + 1);
});

test("without KV one isolate still stops at the daily cap", async () => {
  const { s, isolate } = setup(null);
  const wake = isolate();
  for (let i = 0; s.clock < START + DAY_MS; i++, s.clock += 14 * 60_000) await wake(`ip-${i}`);
  assert.equal(s.upstream.length, WAKE_PER_DAY);
});

test("one address gets its own share only; another visitor is still served", async () => {
  const { s, isolate } = setup(new MemoryStore());
  const wake = isolate();
  for (let i = 0; i < 20; i++, s.clock += WAKE_INTERVAL_MS) await wake("loop");
  assert.equal(s.upstream.length, WAKE_PER_CLIENT_PER_DAY);
  assert.equal((await wake("visitor")).retryAfterMs, null);
  assert.equal(s.upstream.length, WAKE_PER_CLIENT_PER_DAY + 1);
});

test("fail closed: a KV error or an unreadable count sends nothing to the host", async () => {
  for (const failing of ["get", "put"] as const) {
    const store = new MemoryStore();
    store.failing = failing;
    const { s, isolate } = setup(store);
    assert.deepEqual(await isolate()(), { awake: false, retryAfterMs: WAKE_INTERVAL_MS });
    assert.equal(s.upstream.length, 0);
  }
  const store = new MemoryStore();
  store.data.set("wake:2026-01-01", "garbage");
  const { s, isolate } = setup(store);
  assert.deepEqual(await isolate()(), { awake: false, retryAfterMs: DAY_MS });
  assert.equal(s.upstream.length, 0);
});

test("while the host's own 429 pause runs, no wake is taken from the day", async () => {
  const store = new MemoryStore();
  const { s, isolate } = setup(store, 429);
  const wake = isolate();
  assert.equal((await wake("a")).retryAfterMs, 30_000); // the host's pause (default)
  s.clock += 10_000;
  assert.equal((await wake("b")).retryAfterMs, 20_000);
  assert.deepEqual([s.upstream.length, store.gets, store.puts], [1, 1, 1]);
});
