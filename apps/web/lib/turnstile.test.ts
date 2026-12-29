import assert from "node:assert/strict";
import { test } from "node:test";
import { describeSessionError, describeTurnstileError, scriptLoadProblem } from "./turnstile.ts";

test("site-key and domain faults are reported as site-side, never as a visitor problem", () => {
  for (const code of ["110100", "110110", "110200", "400020", "400070", "102001", "110420"]) {
    assert.equal(describeTurnstileError(code).siteSide, true, code);
  }
});

test("challenge failures (automation, extensions, network) are visitor-side with an actionable hint", () => {
  for (const code of ["600010", "600020", "300010", "300030"]) {
    const p = describeTurnstileError(code);
    assert.equal(p.siteSide, false, code);
    assert.equal(p.code, code);
    assert.match(p.hint, /Xác minh lại/);
  }
});

test("clock and browser problems get specific guidance", () => {
  assert.match(describeTurnstileError("110600").hint, /đồng hồ/);
  assert.match(describeTurnstileError("200100").hint, /đồng hồ/);
  assert.match(describeTurnstileError("110500").title, /không được Cloudflare hỗ trợ/);
});

test("unknown or missing codes still produce a message with a code", () => {
  assert.equal(describeTurnstileError(undefined).code, "unknown");
  assert.equal(describeTurnstileError("999999").siteSide, false);
});

test("no message tells the visitor to reload in a loop, except a blocked script", () => {
  const codes = ["110100", "110200", "600010", "300010", "110600", "unknown"];
  for (const code of codes) assert.doesNotMatch(describeTurnstileError(code).hint, /tải lại trang/i, code);
  assert.match(scriptLoadProblem().hint, /challenges\.cloudflare\.com/);
});

test("server-side session errors map to their cause", () => {
  assert.equal(describeSessionError("turnstile_misconfigured", "x").siteSide, true);
  assert.equal(describeSessionError("gateway_not_configured", "x").siteSide, true);
  assert.equal(describeSessionError("turnstile_failed", "Cloudflare từ chối").title, "Cloudflare từ chối");
  assert.match(describeSessionError("service_unavailable", "x").hint, /khởi động/);
  assert.match(describeSessionError("rate_limited", "x").hint, /một giờ/);
});

test("while the server waits out a cold API the visitor sees a Vietnamese 'starting the server, wait' state", async () => {
  const { WAKING_AFTER_MS, WAKING_VI } = await import("./turnstile.ts");
  assert.match(WAKING_VI, /Đang khởi động máy chủ, vui lòng chờ/);
  assert.ok(WAKING_AFTER_MS > 0 && WAKING_AFTER_MS <= 5_000);
});
