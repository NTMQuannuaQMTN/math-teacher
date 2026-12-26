// The Workers KV namespace that counts invited solves (binding INVITE_KV, declared by cloudflare.config.ts only in an
// invite build). Bindings that are not strings are not in process.env, so it is read from "cloudflare:workers".
// Anywhere else (next dev, E2E, unit tests) there is no such module or binding: null, and invite solving fails closed.
import "server-only";
import type { CounterStore } from "./invite";

export async function inviteStore(): Promise<CounterStore | null> {
  try {
    const specifier = "cloudflare:workers";
    const mod = (await import(/* webpackIgnore: true */ /* turbopackIgnore: true */ /* @vite-ignore */ specifier)) as {
      env?: Record<string, unknown>;
    };
    const kv = mod.env?.INVITE_KV as Partial<CounterStore> | undefined;
    return kv && typeof kv.get === "function" && typeof kv.put === "function" ? (kv as CounterStore) : null;
  } catch {
    return null;
  }
}
