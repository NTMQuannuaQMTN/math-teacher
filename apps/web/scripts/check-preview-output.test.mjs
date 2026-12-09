// Unit tests for the free-preview Build Output check (scripts/check-preview-output.mjs) on synthetic outputs.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { checkPreviewOutput } from "./check-preview-output.mjs";

const GOOD_CONFIG = {
  name: "math-tutor-web-preview",
  compatibilityDate: "2026-10-20",
  compatibilityFlags: ["nodejs_compat"],
  assets: { htmlHandling: "none", notFoundHandling: "none", runWorkerFirst: ["/*", "!/_next/static/*"] },
  workersDev: true,
  previewUrls: false,
  env: { ASSETS: { type: "assets" }, API_ORIGIN: { type: "secret" }, API_GATEWAY_SECRET: { type: "secret" } },
  manifest: { type: "partial", mainModule: "index.js", modules: {} },
};
const GOOD_ENTRY = 'const r={"/api/session":1,"/api/v1/:path+":2};var h={fetch(){}};export{h as default}\n';

function makeOutput({ root, config, entry, workers = ["default"], assets = true } = {}) {
  const dir = mkdtempSync(path.join(tmpdir(), "preview-output-"));
  writeFileSync(path.join(dir, "config.json"), JSON.stringify(root ?? { buildContext: { isPreview: false, mode: "production" } }));
  for (const name of workers) {
    const worker = path.join(dir, "workers", name);
    mkdirSync(path.join(worker, "bundle"), { recursive: true });
    writeFileSync(path.join(worker, "worker.config.json"), JSON.stringify(config ?? GOOD_CONFIG));
    writeFileSync(path.join(worker, "bundle", "index.js"), entry ?? GOOD_ENTRY);
    if (assets) {
      mkdirSync(path.join(worker, "assets", "_next", "static"), { recursive: true });
      writeFileSync(path.join(worker, "assets", "_next", "static", "app.js"), "console.log(1)");
    }
  }
  return dir;
}

function problemsFor(options) {
  const dir = makeOutput(options);
  try {
    return checkPreviewOutput(dir);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

function assertRefused(options, fragment) {
  const problems = problemsFor(options);
  assert.ok(
    problems.some((problem) => problem.includes(fragment)),
    `expected a problem containing ${JSON.stringify(fragment)}, got ${JSON.stringify(problems)}`,
  );
}

test("the expected preview Worker output passes", () => {
  assert.deepEqual(problemsFor(), []);
});

test("a missing output directory is refused", () => {
  assert.match(checkPreviewOutput(path.join(tmpdir(), "does-not-exist-preview-output"))[0], /not found/);
});

test("a production-profile build (wrong Worker name) is refused", () => {
  assertRefused({ config: { ...GOOD_CONFIG, name: "math-tutor-web" } }, "expected \"math-tutor-web-preview\"");
});

test("a Preview-mode or non-production build is refused", () => {
  assertRefused({ root: { buildContext: { isPreview: true, mode: "production" } } }, "isPreview must be false");
  assertRefused({ root: { buildContext: { isPreview: false, mode: "preview" } } }, "mode must be");
});

test("workers.dev must be on and preview URLs off", () => {
  assertRefused({ config: { ...GOOD_CONFIG, workersDev: false } }, "workersDev must be true");
  assertRefused({ config: { ...GOOD_CONFIG, previewUrls: true } }, "previewUrls must be false");
});

test("Containers, Durable Objects, routes and other unexpected settings are refused", () => {
  assertRefused({ config: { ...GOOD_CONFIG, containers: [{ className: "Api" }] } }, "unexpected Worker settings: containers");
  assertRefused({ config: { ...GOOD_CONFIG, routes: [{ pattern: "example.com/*" }] } }, "unexpected Worker settings: routes");
  assertRefused(
    { config: { ...GOOD_CONFIG, env: { ...GOOD_CONFIG.env, API: { type: "durable-object", className: "Api" } } } },
    "bindings are",
  );
});

test("bindings must be exactly ASSETS plus the two gateway secrets, with the right types", () => {
  const { API_GATEWAY_SECRET, ...withoutSecret } = GOOD_CONFIG.env;
  assertRefused({ config: { ...GOOD_CONFIG, env: withoutSecret } }, "bindings are");
  assertRefused(
    { config: { ...GOOD_CONFIG, env: { ...GOOD_CONFIG.env, API_ORIGIN: { type: "plain_text", value: "https://x" } } } },
    "binding API_ORIGIN has type plain_text",
  );
});

test("an extra Worker in the output is refused", () => {
  assertRefused({ workers: ["default", "api"] }, 'expected only "default"');
});

test("the entry module must exist, stay inside bundle/, export a Worker and keep the gateway and session routes", () => {
  assertRefused({ config: { ...GOOD_CONFIG, manifest: { type: "partial", modules: {} } } }, "mainModule is missing");
  assertRefused({ config: { ...GOOD_CONFIG, manifest: { ...GOOD_CONFIG.manifest, mainModule: "missing.js" } } }, "does not exist");
  assertRefused({ config: { ...GOOD_CONFIG, manifest: { ...GOOD_CONFIG.manifest, mainModule: "../x.js" } } }, "outside bundle/");
  assertRefused({ entry: 'const r={"/api/session":1,"/api/v1/:path+":2};\n' }, "no default export");
  assertRefused({ entry: 'const r={"/api/session":1};export default {}\n' }, "does not route /api/v1/:path+");
});

test("missing static assets are refused", () => {
  assertRefused({ assets: false }, "assets/ is missing or empty");
});
