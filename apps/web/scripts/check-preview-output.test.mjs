// Unit tests for the free-preview Build Output check (scripts/check-preview-output.mjs) on synthetic outputs.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { checkPreviewOutput } from "./check-preview-output.mjs";

const GOOD_CONFIG = {
  name: "math-teacher",
  compatibilityDate: "2026-10-20",
  compatibilityFlags: ["nodejs_compat"],
  assets: { htmlHandling: "none", notFoundHandling: "none", runWorkerFirst: ["/*", "!/_next/static/*"] },
  workersDev: true,
  previewUrls: false,
  env: { ASSETS: { type: "assets" }, API_ORIGIN: { type: "secret" }, API_GATEWAY_SECRET: { type: "secret" } },
  manifest: { type: "partial", mainModule: "index.js", modules: {} },
};
// A made-up key in the real-key format (not a key of any widget).
const FAKE_SITE_KEY = "0x4AAAAAAAfakeSiteKey000";
const GOOD_ENTRY =
  'const r={"/api/session":1,"/api/v1/:path+":2};' +
  `var l=()=>jsx(G,{turnstileSiteKey:\`${FAKE_SITE_KEY}\`});var h={fetch(){}};export{h as default}\n`;
const GOOD_CLIENT = 'console.log("Lời giải, gợi ý… chưa có trong bản xem trước")';

function makeOutput({ root, config, entry, workers = ["default"], assets = true, client = GOOD_CLIENT, extra = {} } = {}) {
  const dir = mkdtempSync(path.join(tmpdir(), "preview-output-"));
  writeFileSync(path.join(dir, "config.json"), JSON.stringify(root ?? { buildContext: { isPreview: false, mode: "production" } }));
  for (const name of workers) {
    const worker = path.join(dir, "workers", name);
    mkdirSync(path.join(worker, "bundle"), { recursive: true });
    writeFileSync(path.join(worker, "worker.config.json"), JSON.stringify(config ?? GOOD_CONFIG));
    writeFileSync(path.join(worker, "bundle", "index.js"), entry ?? GOOD_ENTRY);
    if (assets) {
      mkdirSync(path.join(worker, "assets", "_next", "static"), { recursive: true });
      writeFileSync(path.join(worker, "assets", "_next", "static", "app.js"), client);
    }
    for (const [relative, content] of Object.entries(extra)) {
      mkdirSync(path.dirname(path.join(worker, relative)), { recursive: true });
      writeFileSync(path.join(worker, relative), content);
    }
  }
  return dir;
}

function problemsFor(options) {
  const dir = makeOutput(options);
  try {
    return checkPreviewOutput(dir, options?.solving ?? "off");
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
  assertRefused({ config: { ...GOOD_CONFIG, name: "math-tutor-web" } }, "expected \"math-teacher\"");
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

test("a build that still ships the solving screens is refused, in client assets or the server bundle", () => {
  assertRefused({ client: `${GOOD_CLIENT};fetch(\`/questions/\${i}/hints/next\`)` }, "still contains the solving UI (hints/next)");
  assertRefused({ extra: { "bundle/ssr/page.js": 'api("solution/reveal")' } }, "still contains the solving UI (solution/reveal)");
  assertRefused({ client: `${GOOD_CLIENT};p("Đang dựng hình…")` }, "still contains the solving UI (Đang dựng hình)");
});

test("the launched preview also refuses the tutor", () => {
  assertRefused({ client: `${GOOD_CLIENT};fetch(\`/sessions/\${s}/work-photo\`)` }, "still contains the solving UI (work-photo)");
});

const SOLVING_CLIENT = 'fetch(`/questions/${i}/hints/next`);fetch(`/questions/${i}/solution/reveal`)';

test("the preview with solving must ship the solving screens and nothing of figures or tutoring", () => {
  assert.deepEqual(problemsFor({ solving: "preview", client: SOLVING_CLIENT }), []);
  assertRefused({ solving: "preview", client: GOOD_CLIENT }, "no client asset has the solving screens");
  assertRefused({ solving: "preview", client: `${SOLVING_CLIENT};p("Đang dựng hình…")` },
    "still contains the figure/tutoring UI (Đang dựng hình)");
  assertRefused({ solving: "preview", client: SOLVING_CLIENT, extra: { "bundle/ssr/page.js": 'api("work-photo")' } },
    "still contains the figure/tutoring UI (work-photo)");
});

test("an unknown solving mode is refused", () => {
  assertRefused({ solving: "full", client: SOLVING_CLIENT }, "MT_PREVIEW_SOLVING must be one of off, preview, invite");
});

test("source maps may quote the solving source", () => {
  assert.deepEqual(problemsFor({ extra: { "bundle/ssr/page.js.map": '{"sourcesContent":["hints/next solution/reveal"]}' } }), []);
});

test("the client must carry the not-in-the-preview-yet copy", () => {
  assertRefused({ client: "console.log(1)" }, "not in the preview yet");
});

test("the Turnstile site key must be built in and must be a real key", () => {
  const entry = (key) => GOOD_ENTRY.replace(FAKE_SITE_KEY, key);
  assertRefused({ entry: entry("") }, "Turnstile site key is empty");
  assertRefused({ entry: entry("1x00000000000000000000AA") }, "a test or malformed key");
  assertRefused({ entry: entry("3x00000000000000000000FF") }, "a test or malformed key");
  assertRefused({ entry: GOOD_ENTRY.replace(/turnstileSiteKey:`[^`]*`/, "x:1") }, "no build-time Turnstile site key");
});

test("CSS url() targets must exist in the output; absolute, data: and remote URLs are not checked", () => {
  const css = "@font-face{src:url(fonts/KaTeX_Main-Regular.woff2) format(\"woff2\")}";
  assertRefused({ extra: { "assets/_next/static/css/app.css": css } }, "CSS url() target(s) missing");
  assert.deepEqual(
    problemsFor({
      extra: {
        "assets/_next/static/css/app.css": `${css}.a{background:url(data:image/png;base64,AA)}.b{background:url("https://x/y.png")}` +
          ".c{background:url('/_next/static/app.js?v=1')}",
        "assets/_next/static/css/fonts/KaTeX_Main-Regular.woff2": "font",
      },
    }),
    [],
  );
});

const INVITE_KV_ID = "0123456789abcdef0123456789abcdef";
const INVITE_CONFIG = {
  ...GOOD_CONFIG,
  env: { ...GOOD_CONFIG.env, MT_INVITE_SECRET: { type: "secret" }, INVITE_KV: { type: "kv", id: INVITE_KV_ID } },
};
const INVITE_ENTRY = GOOD_ENTRY.replace('"/api/v1/:path+":2', '"/api/v1/:path+":2,"/api/invite":3');
const INVITE_CLIENT = `${SOLVING_CLIENT};${GOOD_CLIENT}`;

test("the invite-only build ships solving, the public not-yet copy, the invite route and its two bindings", () => {
  assert.deepEqual(problemsFor({ solving: "invite", config: INVITE_CONFIG, entry: INVITE_ENTRY, client: INVITE_CLIENT }), []);
  assertRefused({ solving: "invite", config: INVITE_CONFIG, entry: INVITE_ENTRY, client: GOOD_CLIENT }, "no client asset has the solving screens");
  assertRefused({ solving: "invite", config: INVITE_CONFIG, entry: INVITE_ENTRY, client: SOLVING_CLIENT }, "not in the preview yet");
  assertRefused({ solving: "invite", config: INVITE_CONFIG, entry: GOOD_ENTRY, client: INVITE_CLIENT }, "does not route /api/invite");
  assertRefused({ solving: "invite", config: GOOD_CONFIG, entry: INVITE_ENTRY, client: INVITE_CLIENT }, "bindings are");
  const noId = { ...INVITE_CONFIG, env: { ...INVITE_CONFIG.env, INVITE_KV: { type: "kv" } } };
  assertRefused({ solving: "invite", config: noId, entry: INVITE_ENTRY, client: INVITE_CLIENT }, "INVITE_KV has no KV namespace id");
  assertRefused(
    { solving: "invite", config: INVITE_CONFIG, entry: INVITE_ENTRY, client: `${INVITE_CLIENT};p("Đang dựng hình…")` },
    "figure/tutoring UI",
  );
});

test("the invite bindings are refused outside the invite build", () => {
  assertRefused({ config: INVITE_CONFIG }, "bindings are");
  assertRefused({ solving: "preview", config: INVITE_CONFIG, client: SOLVING_CLIENT }, "bindings are");
});
