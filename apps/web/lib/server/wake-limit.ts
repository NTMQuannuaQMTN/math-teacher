// How often the public, unauthenticated /api/wake may reach the API host. Every request that reaches Render restarts
// its 15-minute idle timer, so a per-minute limit would not stop a slow loop from keeping the instance awake: this
// also caps the day.
//
// - WAKE_INTERVAL_MS between wakes, for all visitors together. Nobody loses by it: after one wake the host is booting
//   (≤ ~5.5 min seen) or up for at least 15 min.
// - WAKE_PER_DAY in total and WAKE_PER_CLIENT_PER_DAY per address (UTC day), so one address cannot use up the day.
//
// The interval and the total are kept in Workers KV when the build has it (the invite build's INVITE_KV), so they
// outlive an isolate and are shared between them; KV is eventually consistent, so simultaneous requests in different
// places can slightly overshoot. Without KV, and always for the per-address count, they are per isolate (best effort;
// addresses are never stored). KV is read only when this isolate would allow a wake, so a flood costs no KV quota.
// If KV fails, the wake is refused: a visitor then only loses the head start, since their session request still wakes
// the API. Pure (store and clock injectable) so it is unit-tested without a network.
import type { CounterStore } from "./invite";

export const WAKE_INTERVAL_MS = 10 * 60_000;
export const WAKE_PER_DAY = 24;
export const WAKE_PER_CLIENT_PER_DAY = 6;
const DAY_MS = 24 * 3_600_000;

/** Takes one wake for this client: null when allowed, else how long to wait (ms). */
export type WakeLimit = (client: string) => Promise<number | null>;

/** "<count>:<time of the last wake>"; an unreadable value counts as a used-up day (fail closed). */
function parse(raw: string | null): { count: number; last: number } {
  if (raw === null) return { count: 0, last: 0 };
  const match = /^(\d{1,6}):(\d{1,15})$/.exec(raw);
  return match ? { count: Number(match[1]), last: Number(match[2]) } : { count: WAKE_PER_DAY, last: 0 };
}

export function createWakeLimit(
  getStore: () => Promise<CounterStore | null>,
  now: () => number = Date.now,
): WakeLimit {
  let day = -1;
  let count = 0;
  let nextAt = 0;
  const clients = new Map<string, number>(); // only allowed wakes are recorded: at most WAKE_PER_DAY entries

  return async (client) => {
    const t = now();
    const today = Math.floor(t / DAY_MS);
    const untilTomorrow = (today + 1) * DAY_MS - t;
    if (today !== day) {
      day = today;
      count = 0;
      clients.clear();
    }
    const used = clients.get(client) ?? 0;
    if (count >= WAKE_PER_DAY || used >= WAKE_PER_CLIENT_PER_DAY) return untilTomorrow;
    if (t < nextAt) return nextAt - t;

    nextAt = t + WAKE_INTERVAL_MS; // before the first await: concurrent requests here are refused
    try {
      const store = await getStore();
      if (store) {
        const key = `wake:${new Date(t).toISOString().slice(0, 10)}`;
        const saved = parse(await store.get(key));
        count = Math.max(count, saved.count);
        if (count >= WAKE_PER_DAY) return untilTomorrow;
        if (t < saved.last + WAKE_INTERVAL_MS) {
          nextAt = saved.last + WAKE_INTERVAL_MS;
          return nextAt - t;
        }
        await store.put(key, `${count + 1}:${t}`, { expirationTtl: (2 * DAY_MS) / 1_000 });
      }
    } catch {
      console.warn("wake_limit_store_failed");
      return WAKE_INTERVAL_MS;
    }
    count += 1;
    clients.set(client, used + 1);
    return null;
  };
}
