import assert from "node:assert/strict";
import { test } from "node:test";
import { GatewayConfigError, validateApiOrigin, validateGatewaySecret } from "./origin.ts";

test("accepts an https origin and loopback http", () => {
  assert.equal(validateApiOrigin("https://math-tutor-api-preview.onrender.com/"), "https://math-tutor-api-preview.onrender.com");
  assert.equal(validateApiOrigin("http://127.0.0.1:8011"), "http://127.0.0.1:8011");
  assert.equal(validateApiOrigin("http://localhost:8000"), "http://localhost:8000");
});

test("refuses missing, placeholder, plain-http, credentialed or path origins", () => {
  for (const bad of [
    undefined,
    "",
    "https://REPLACE_ME_RENDER_SERVICE.onrender.com",
    "http://math-tutor-api-preview.onrender.com",
    "https://user:pw@api.example.com",
    "https://api.example.com/api/v1",
    "not a url",
  ]) {
    assert.throws(() => validateApiOrigin(bad), GatewayConfigError, String(bad));
  }
});

test("gateway secret: required in production, never a placeholder", () => {
  assert.equal(validateGatewaySecret("s3cret-value", "production"), "s3cret-value");
  assert.equal(validateGatewaySecret(undefined, "development"), null);
  assert.throws(() => validateGatewaySecret(undefined, "production"), GatewayConfigError);
  assert.throws(() => validateGatewaySecret("REPLACE_ME_GATEWAY_SECRET", "development"), GatewayConfigError);
});
