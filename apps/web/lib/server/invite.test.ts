import assert from "node:assert/strict";
import { test } from "node:test";
import { randomBytes } from "node:crypto";
import {
  DAILY_LIMIT_REFUSAL,
  INVITE_TTL_SECONDS,
  MAX_SOLVES_PER_DAY,
  SPEND_LIMIT_REFUSAL,
  type CounterStore,
  admitSolve,
  budgetDay,
  codeMatches,
  inviteCookie,
  inviteSecret,
  issueInvite,
  solvesToday,
  spentFromUsage,
  verifyInvite,
  withTrustLabel,
} from "./invite.ts";

// Made up on every run (32 random bytes, base64url, the shape of a real MT_INVITE_SECRET), so no secret-shaped value
// lives in the repository; scripts/secret-scan.test.mjs refuses one. The "mt" prefix keeps inviteSecret() from
// rejecting it as a placeholder (change…/test…).
const madeUpSecret = () => `mt${randomBytes(32).toString("base64url")}`;
const SECRET = madeUpSecret();
const OTHER = madeUpSecret();
const NOW = Date.UTC(2026, 11, 26, 6, 0, 0); // 14:00 in Singapore

class MemoryStore implements CounterStore {
  data = new Map<string, string>();
  async get(key: string) {
    return this.data.get(key) ?? null;
  }
  async put(key: string, value: string) {
    this.data.set(key, value);
  }
}

test("the invite secret must be configured and long enough to be random (fail closed)", () => {
  assert.equal(inviteSecret(undefined), null);
  assert.equal(inviteSecret(""), null);
  assert.equal(inviteSecret("short-secret"), null);
  assert.equal(inviteSecret("x".repeat(64)), null);
  assert.equal(inviteSecret("change-me".padEnd(50, "_")), null);
  assert.equal(inviteSecret("placeholder".padEnd(50, "_")), null);
  assert.equal(inviteSecret(`  ${SECRET} `), SECRET);
});

test("only the exact code is accepted", async () => {
  assert.equal(await codeMatches(SECRET, SECRET), true);
  assert.equal(await codeMatches(` ${SECRET}\n`, SECRET), true);
  assert.equal(await codeMatches(OTHER, SECRET), false);
  assert.equal(await codeMatches("", SECRET), false);
  assert.equal(await codeMatches(undefined, SECRET), false);
  assert.equal(await codeMatches(SECRET, null), false);
  assert.equal(await codeMatches(SECRET.slice(0, -1), SECRET), false);
});

test("an invite cookie verifies only with its secret, unaltered and unexpired", async () => {
  const { value, expiry } = await issueInvite(SECRET, NOW);
  assert.equal(expiry, NOW / 1000 + INVITE_TTL_SECONDS);
  assert.equal(await verifyInvite(value, SECRET, NOW), true);
  assert.equal(await verifyInvite(value, OTHER, NOW), false);
  assert.equal(await verifyInvite(value, null, NOW), false);
  assert.equal(await verifyInvite(null, SECRET, NOW), false);
  assert.equal(await verifyInvite(value, SECRET, (expiry + 1) * 1000), false, "expired");
  const [v, exp, sig = ""] = value.split(".");
  assert.equal(await verifyInvite(`${v}.${Number(exp) + 3600}.${sig}`, SECRET, NOW), false, "expiry changed");
  assert.equal(await verifyInvite(`${v}.${exp}.${sig.slice(0, -2)}AA`, SECRET, NOW), false, "signature changed");
  assert.equal(await verifyInvite(`v2.${exp}.${sig}`, SECRET, NOW), false);
  assert.equal(await verifyInvite("v1.abc.def", SECRET, NOW), false);
  const far = Math.floor(NOW / 1000) + INVITE_TTL_SECONDS * 10;
  assert.equal(await verifyInvite(`v1.${far}.${sig}`, SECRET, NOW), false, "expiry beyond the TTL");
});

test("the invite cookie is HttpOnly, SameSite=Lax and Secure in production", () => {
  const cookie = inviteCookie("v1.1.x", 1, true);
  assert.match(cookie, /^mt_invite=v1\.1\.x; Path=\/; HttpOnly; SameSite=Lax; Secure; Expires=/);
  assert.doesNotMatch(inviteCookie("v", 1, false), /Secure/);
});

test("at most three new solves a day, counted per Singapore day", async () => {
  const store = new MemoryStore();
  for (let i = 0; i < MAX_SOLVES_PER_DAY; i++) {
    const admitted = await admitSolve(store, 0, NOW);
    assert.equal(admitted.ok, true, `solve ${i + 1}`);
  }
  const fourth = await admitSolve(store, 0, NOW);
  assert.deepEqual(fourth, { ok: false, refusal: DAILY_LIMIT_REFUSAL });
  assert.equal(DAILY_LIMIT_REFUSAL.status, 429);
  // 16:00 UTC is midnight in Singapore: a new day.
  const nextDay = Date.UTC(2026, 11, 26, 16, 0, 1);
  assert.equal(budgetDay(NOW), "2026-12-26");
  assert.equal(budgetDay(nextDay), "2026-12-27");
  assert.equal((await admitSolve(store, 0, nextDay)).ok, true);
});

test("a solve that started no job gives its count back", async () => {
  const store = new MemoryStore();
  const admitted = await admitSolve(store, 0, NOW);
  assert.ok(admitted.ok);
  assert.equal(await solvesToday(store, NOW), 1);
  await admitted.release();
  assert.equal(await solvesToday(store, NOW), 0);
});

test("a new solve needs SGD 0.30 of room under SGD 1.00 of the user's spend today", async () => {
  const store = new MemoryStore();
  assert.equal((await admitSolve(store, 0.7, NOW)).ok, true);
  assert.deepEqual(await admitSolve(store, 0.71, NOW), { ok: false, refusal: SPEND_LIMIT_REFUSAL });
  assert.deepEqual(await admitSolve(store, Number.NaN, NOW), { ok: false, refusal: SPEND_LIMIT_REFUSAL });
  assert.deepEqual(await admitSolve(store, -1, NOW), { ok: false, refusal: SPEND_LIMIT_REFUSAL });
  assert.equal(await solvesToday(store, NOW), 1, "refusals take no count");
});

test("an unreadable counter counts as a full day (fail closed)", async () => {
  const store = new MemoryStore();
  store.data.set(`invite-solves:${budgetDay(NOW)}`, "garbage");
  assert.deepEqual(await admitSolve(store, 0, NOW), { ok: false, refusal: DAILY_LIMIT_REFUSAL });
});

test("spend today is read from the API's usage body (Decimal as string or number)", () => {
  assert.equal(spentFromUsage({ me: { spent_sgd: "0.1234", calls: 2 } }), 0.1234);
  assert.equal(spentFromUsage({ me: { spent_sgd: 0.5 } }), 0.5);
  assert.ok(Number.isNaN(spentFromUsage({})));
  assert.ok(Number.isNaN(spentFromUsage(null)));
});

const OLD_SOLUTION = {
  id: "s1", question_id: "q1", status: "done", verification_status: "VERIFIED", solved: true, hints: [], hints_total: 3,
};

test("a solution from an API without trust labels reads best effort, never verified", () => {
  assert.deepEqual(withTrustLabel(OLD_SOLUTION), {
    ...OLD_SOLUTION, trust: "best_effort", trust_reasons: ["trust_not_assessed"], ocr_doubts: [],
  });
  const running = withTrustLabel({ ...OLD_SOLUTION, status: "running" }) as { trust: string; trust_reasons: string[] };
  assert.equal(running.trust, "none");
  assert.deepEqual(running.trust_reasons, []);
  const solve = withTrustLabel({ solution: OLD_SOLUTION, job: { id: "j" }, cached: false }) as { solution: { trust: string } };
  assert.equal(solve.solution.trust, "best_effort");
});

test("invited solving never shows verified, even when the API says so", () => {
  const verified = { ...OLD_SOLUTION, trust: "verified", trust_reasons: [], ocr_doubts: [] };
  const shown = withTrustLabel(verified) as { trust: string; trust_reasons: string[] };
  assert.equal(shown.trust, "best_effort");
  assert.deepEqual(shown.trust_reasons, ["trust_not_assessed"]);
});

test("the API's own best-effort label is kept, and other bodies are untouched", () => {
  const labelled = { ...OLD_SOLUTION, trust: "best_effort", trust_reasons: ["ocr_uncertain"], ocr_doubts: ["x"] };
  assert.equal(withTrustLabel(labelled), labelled);
  const error = { error: { code: "x" } };
  assert.equal(withTrustLabel(error), error);
  assert.equal(withTrustLabel(null), null);
  const list = [OLD_SOLUTION];
  assert.equal(withTrustLabel(list), list);
});
