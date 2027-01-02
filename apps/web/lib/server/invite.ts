// Invite-only solving (build mode NEXT_PUBLIC_MT_SOLVING=invite, lib/features.ts): who may solve, and how much.
//
// - The invite code IS the Worker secret MT_INVITE_SECRET (at least 32 random bytes, base64url). Whoever holds it is the
//   invited tester (the owner); rotating the secret revokes the code and every invite cookie at once.
// - POST /api/invite checks the code and sets an HttpOnly cookie `v1.<expiry>.<HMAC-SHA256(secret, expiry)>`; the
//   gateway (app/api/v1/[...path]/route.ts) opens the solving paths only for a browser whose cookie verifies.
// - Spending, on top of the API's own caps (per question SGD 0.30, per user per day, daily ceiling): at most
//   MAX_SOLVES_PER_DAY new solves a day for all invited browsers together (counted in Workers KV), and a new solve only
//   while the user's AI spend today leaves QUESTION_SGD of room under DAILY_SOLVING_SGD (GET /api/v1/usage).
// - Without the secret or the KV store, invite solving fails closed: nothing is opened.
//
// Pure (WebCrypto only, no "server-only"): unit-tested in lib/server/invite.test.ts.

export const INVITE_COOKIE = "mt_invite";
/** Gateway → API: this request's browser holds a valid invite. Keep in step with services/api/app/api/deps.py. */
export const INVITED_HEADER = "X-Solving-Invite";
export const INVITE_TTL_SECONDS = 14 * 24 * 3600;
export const MAX_SOLVES_PER_DAY = 3;
export const DAILY_SOLVING_SGD = 1.0;
export const QUESTION_SGD = 0.3;
/** Same day boundary as the API's budget (services/api/app/config.py budget_timezone). */
export const BUDGET_TIMEZONE = "Asia/Singapore";
const MIN_SECRET_LENGTH = 43; // 32 bytes in base64url

const encoder = new TextEncoder();

/** The configured invite secret, or null (invite disabled, fail closed) when missing or too short to be random. */
export function inviteSecret(value: string | undefined): string | null {
  const secret = value?.trim();
  if (!secret || secret.length < MIN_SECRET_LENGTH || /^(change|placeholder|test|x+$)/i.test(secret)) return null;
  return secret;
}

function base64url(bytes: ArrayBuffer): string {
  let binary = "";
  for (const byte of new Uint8Array(bytes)) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64url(text: string): Uint8Array<ArrayBuffer> | null {
  if (!/^[A-Za-z0-9_-]+$/.test(text)) return null;
  try {
    const binary = atob(text.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((text.length + 3) % 4));
    return Uint8Array.from(binary, (c) => c.charCodeAt(0)) as Uint8Array<ArrayBuffer>;
  } catch {
    return null;
  }
}

async function hmacKey(secret: string): Promise<CryptoKey> {
  return crypto.subtle.importKey("raw", encoder.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, [
    "sign",
    "verify",
  ]);
}

function payload(expiry: number): Uint8Array<ArrayBuffer> {
  return encoder.encode(`mt-invite|v1|${expiry}`) as Uint8Array<ArrayBuffer>;
}

/** Cookie value for a browser that just presented the right code. */
export async function issueInvite(secret: string, nowMs = Date.now()): Promise<{ value: string; expiry: number }> {
  const expiry = Math.floor(nowMs / 1000) + INVITE_TTL_SECONDS;
  const signature = await crypto.subtle.sign("HMAC", await hmacKey(secret), payload(expiry));
  return { value: `v1.${expiry}.${base64url(signature)}`, expiry };
}

/** Whether a cookie value was issued with this secret and has not expired (constant-time signature check). */
export async function verifyInvite(value: string | null, secret: string | null, nowMs = Date.now()): Promise<boolean> {
  if (!value || !secret) return false;
  const [version, expiryText, signatureText, ...rest] = value.split(".");
  if (rest.length || version !== "v1" || !expiryText || !signatureText || !/^\d{1,12}$/.test(expiryText)) return false;
  const expiry = Number(expiryText);
  if (expiry <= Math.floor(nowMs / 1000) || expiry > Math.floor(nowMs / 1000) + INVITE_TTL_SECONDS) return false;
  const signature = fromBase64url(signatureText);
  if (!signature) return false;
  return crypto.subtle.verify("HMAC", await hmacKey(secret), signature, payload(expiry));
}

/** Whether a submitted code is the secret (both hashed first, then compared in constant time). */
export async function codeMatches(code: unknown, secret: string | null): Promise<boolean> {
  if (typeof code !== "string" || !secret || code.length > 512) return false;
  const [a, b] = await Promise.all([
    crypto.subtle.digest("SHA-256", encoder.encode(code.trim())),
    crypto.subtle.digest("SHA-256", encoder.encode(secret)),
  ]);
  const x = new Uint8Array(a);
  const y = new Uint8Array(b);
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= (x[i] ?? 0) ^ (y[i] ?? 1);
  return diff === 0;
}

export function inviteCookie(value: string, expiry: number, secure: boolean): string {
  return `${INVITE_COOKIE}=${value}; Path=/; HttpOnly; SameSite=Lax${secure ? "; Secure" : ""}; Expires=${new Date(
    expiry * 1000,
  ).toUTCString()}`;
}

export function clearedInviteCookie(): string {
  return `${INVITE_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0`;
}

// --- Daily limits -------------------------------------------------------------------------------------------------

/** The subset of a Workers KV namespace used here (so tests can pass a Map-backed fake). */
export interface CounterStore {
  get(key: string): Promise<string | null>;
  put(key: string, value: string, options?: { expirationTtl?: number }): Promise<void>;
}

export function budgetDay(nowMs = Date.now()): string {
  // en-CA formats as YYYY-MM-DD.
  return new Intl.DateTimeFormat("en-CA", { timeZone: BUDGET_TIMEZONE, year: "numeric", month: "2-digit", day: "2-digit" })
    .format(new Date(nowMs));
}

function counterKey(nowMs: number): string {
  return `invite-solves:${budgetDay(nowMs)}`;
}

export async function solvesToday(store: CounterStore, nowMs = Date.now()): Promise<number> {
  const raw = await store.get(counterKey(nowMs));
  const count = Number(raw ?? "0");
  return Number.isFinite(count) && count >= 0 ? Math.floor(count) : MAX_SOLVES_PER_DAY; // unreadable → treat as full
}

async function writeCount(store: CounterStore, count: number, nowMs: number): Promise<void> {
  await store.put(counterKey(nowMs), String(Math.max(0, count)), { expirationTtl: 3 * 24 * 3600 });
}

export type Refusal = { status: number; code: string; message: string };

export const DAILY_LIMIT_REFUSAL: Refusal = {
  status: 429,
  code: "invite_daily_limit",
  message: `Đã dùng hết ${MAX_SOLVES_PER_DAY} lượt giải mới hôm nay của chế độ thử nghiệm. Hãy quay lại vào ngày mai.`,
};
export const SPEND_LIMIT_REFUSAL: Refusal = {
  status: 402,
  code: "invite_spend_limit",
  message: `Hạn mức chi phí giải bài hôm nay (khoảng SGD ${DAILY_SOLVING_SGD.toFixed(2)}) không còn đủ cho một câu mới. Hãy quay lại vào ngày mai.`,
};
export const LIMITS_UNAVAILABLE_REFUSAL: Refusal = {
  status: 503,
  code: "invite_limits_unavailable",
  message: "Chưa kiểm tra được giới hạn giải bài nên tạm thời chưa giải. Hãy thử lại sau.",
};

/**
 * Admit one new solve, before any call reaches the API: refuse when today's count is used up or the user's spend today
 * (from GET /api/v1/usage, `me.spent_sgd`) leaves less than one question's budget under the daily solving allowance.
 * On admission the count is taken immediately (fail closed); `release` gives it back when no new job was started.
 */
export async function admitSolve(
  store: CounterStore,
  spentTodaySgd: number,
  nowMs = Date.now(),
): Promise<{ ok: true; release: () => Promise<void> } | { ok: false; refusal: Refusal }> {
  const count = await solvesToday(store, nowMs);
  if (count >= MAX_SOLVES_PER_DAY) return { ok: false, refusal: DAILY_LIMIT_REFUSAL };
  if (!Number.isFinite(spentTodaySgd) || spentTodaySgd < 0 || spentTodaySgd + QUESTION_SGD > DAILY_SOLVING_SGD + 1e-9) {
    return { ok: false, refusal: SPEND_LIMIT_REFUSAL };
  }
  await writeCount(store, count + 1, nowMs);
  return {
    ok: true,
    release: async () => writeCount(store, (await solvesToday(store, nowMs)) - 1, nowMs),
  };
}

/** `me.spent_sgd` from the API's usage body, or NaN when it is not there (then admission refuses). */
export function spentFromUsage(body: unknown): number {
  const spent = (body as { me?: { spent_sgd?: unknown } } | null)?.me?.spent_sgd;
  const value = typeof spent === "string" ? Number(spent) : typeof spent === "number" ? spent : Number.NaN;
  return value;
}

// --- Trust label of invited solving: never "verified" --------------------------------------------------------------

type SolutionLike = { status?: unknown; trust?: unknown; trust_reasons?: unknown; ocr_doubts?: unknown };

function labelled<T extends SolutionLike>(solution: T): T {
  // The API's own label (verification/trust.py) stands, except "verified": the release gate that backs that label is
  // closed while solving is invite-only.
  if (typeof solution.trust === "string" && solution.trust !== "verified") return solution;
  return {
    ...solution,
    trust: solution.status === "done" ? "best_effort" : "none",
    trust_reasons: solution.status === "done" ? ["trust_not_assessed"] : [],
    ocr_doubts: Array.isArray(solution.ocr_doubts) ? solution.ocr_doubts : [],
  };
}

/**
 * Make every finished solution "best_effort": when the API sends no label (older than services/api/app/verification/
 * trust.py) or says "verified", the reason is "trust_not_assessed". Handles both SolutionOut
 * and SolveRequestOut ({ solution, job, cached }). Leaves anything else untouched.
 */
export function withTrustLabel(body: unknown): unknown {
  if (!body || typeof body !== "object" || Array.isArray(body)) return body;
  const record = body as Record<string, unknown>;
  if (record.solution && typeof record.solution === "object" && "cached" in record) {
    return { ...record, solution: labelled(record.solution as SolutionLike) };
  }
  if ("status" in record && "question_id" in record) return labelled(record as SolutionLike);
  return body;
}
