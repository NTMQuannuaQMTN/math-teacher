// Checks the Cloudflare Build Output of the free-preview Worker before anything is uploaded.
//
// `npm run build:preview` writes .cloudflare/output/v0 (Build Output Specification). `vinext-cloudflare deploy
// --skip-build` hands exactly that directory to `cf deploy --prebuilt`, so this is what would go live. The check is
// local only: it reads files and contacts nothing.
//
// It refuses output that is not the frontend-only preview Worker: wrong name (e.g. a production build, where
// MT_DEPLOY_PROFILE did not reach the build), a Preview-mode build, extra Workers, bindings other than ASSETS and the
// two gateway secrets, Containers/Durable Objects/routes or any other unexpected setting, a missing or non-Worker
// entry module, a bundle without the gateway/session routes, or missing static assets.
//
// It also refuses a preview that would mislead or lock visitors out: by default (MT_PREVIEW_SOLVING unset or "off") one
// still shipping the solving screens (hints, full solutions, the geometry figure panel, the tutor; built without
// NEXT_PUBLIC_MT_SOLVING=off, see lib/features.ts) or missing the "not in the preview yet" copy; with
// MT_PREVIEW_SOLVING=preview, one shipping the figure panel or the tutor, or not shipping the solving screens; with
// MT_PREVIEW_SOLVING=invite (solving for invited testers only), the same as "preview" plus the public "not in the preview
// yet" copy, the /api/invite route and exactly two more bindings (MT_INVITE_SECRET, INVITE_KV with an id); and one
// whose Turnstile site key is empty or a Cloudflare test key (built without NEXT_PUBLIC_TURNSTILE_SITE_KEY: visitors
// could not start a session). Source maps are not checked: they carry the
// original source text, not code that runs.
//
// Every relative url() in the client CSS must point at a file in the output (KaTeX's fonts once went missing: a
// stylesheet @import-ed through Tailwind kept url(fonts/…) that no longer resolved, and the build emitted no fonts).
//
// Usage: node scripts/check-preview-output.mjs [output dir, default .cloudflare/output/v0]
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const PREVIEW_WORKER_NAME = "math-teacher";
export const DEFAULT_OUTPUT_DIR = ".cloudflare/output/v0";

const ALLOWED_WORKER_KEYS = new Set([
  "name",
  "compatibilityDate",
  "compatibilityFlags",
  "assets",
  "workersDev",
  "previewUrls",
  "env",
  "manifest",
]);
const EXPECTED_BINDINGS = { ASSETS: "assets", API_ORIGIN: "secret", API_GATEWAY_SECRET: "secret" };
// The server-side gateway and session routes must be in the Worker, not replaced by an assets-only deployment.
const REQUIRED_ROUTES = ["/api/session", "/api/v1/:path+"];
const INVITE_ROUTE = "/api/invite";
const INVITE_BINDINGS = { MT_INVITE_SECRET: "secret", INVITE_KV: "kv" };
const DEFAULT_EXPORT = /export\s*\{[^}]*\bas\s+default\b[^}]*\}|export\s+default\b/;
// API paths only the solving screens call (app/questions/[id]/page.tsx); the figure panel's status text
// (components/GeometryPanel.tsx, "Vẽ hình": a paid model call) and the tutor's photo upload path
// (components/TutorPanel.tsx); and part of SOLVING_LATER_VI (lib/features.ts).
const SOLVING_MARKERS = ["hints/next", "solution/reveal"];
const TUTORING_MARKERS = ["Đang dựng hình", "work-photo"];
const SOLVING_LATER_MARKER = "chưa có trong bản xem trước";
// What the build was asked to ship (package.json build:preview: NEXT_PUBLIC_MT_SOLVING=${MT_PREVIEW_SOLVING:-off}).
// "off": upload, OCR and review only. "preview": also solving (solve, hints, full solution), never figures or tutoring.
// "invite": the "preview" screens, offered only to invited browsers (lib/server/invite.ts); the public sees "off".
export const PREVIEW_SOLVING_MODES = ["off", "preview", "invite"];
// The layout passes the build-time site key to the session gate as this prop (app/layout.tsx). Real keys start with
// "0x4"; Cloudflare's test keys (1x…, 2x…, 3x…) always pass or always fail and must not reach the preview.
const SITE_KEY_PROP = /turnstileSiteKey:\s*(["'`])([^"'`]*)\1/;
const REAL_SITE_KEY = /^0x4[A-Za-z0-9_-]{18,}$/;

function readJson(file, problems) {
  try {
    return JSON.parse(readFileSync(file, "utf8"));
  } catch (error) {
    problems.push(`${file}: missing or not valid JSON (${error.code ?? error.name})`);
    return undefined;
  }
}

/** Runnable code files (.js/.mjs) under dir, source maps excluded. */
function codeFiles(dir) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).flatMap((entry) => {
    const full = path.join(dir, entry);
    if (statSync(full).isDirectory()) return codeFiles(full);
    return /\.m?js$/.test(entry) ? [full] : [];
  });
}

/** Files with the given extension under dir. */
function filesWithExtension(dir, extension) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).flatMap((entry) => {
    const full = path.join(dir, entry);
    if (statSync(full).isDirectory()) return filesWithExtension(full, extension);
    return entry.endsWith(extension) ? [full] : [];
  });
}

const CSS_URL = /url\(\s*(["']?)([^"')]+)\1\s*\)/g;

/** Relative url() targets in the client CSS that are not files in the output, as "css file → url". */
function missingCssUrls(assetsDir) {
  const missing = [];
  for (const file of filesWithExtension(assetsDir, ".css")) {
    for (const [, , raw] of readFileSync(file, "utf8").matchAll(CSS_URL)) {
      const target = raw.trim().split(/[?#]/)[0];
      if (!target || /^(data:|https?:|\/\/|#)/i.test(raw.trim())) continue;
      const resolved = target.startsWith("/") ? path.join(assetsDir, target) : path.resolve(path.dirname(file), target);
      if (!existsSync(resolved)) missing.push(`${path.relative(assetsDir, file)} → ${raw.trim()}`);
    }
  }
  return [...new Set(missing)];
}

function hasFileUnder(dir) {
  for (const entry of readdirSync(dir)) {
    const full = path.join(dir, entry);
    if (statSync(full).isDirectory() ? hasFileUnder(full) : true) return true;
  }
  return false;
}

/** Returns a list of problems (empty when the output is the expected preview Worker). Never throws for bad output. */
export function checkPreviewOutput(outputDir = DEFAULT_OUTPUT_DIR, solving = process.env.MT_PREVIEW_SOLVING || "off") {
  const problems = [];
  if (!existsSync(outputDir)) return [`${outputDir}: not found. Run \`npm run build:preview\` first.`];

  const root = readJson(path.join(outputDir, "config.json"), problems);
  if (root) {
    if (root.buildContext?.isPreview !== false) problems.push("config.json: buildContext.isPreview must be false");
    if (root.buildContext?.mode !== "production") problems.push('config.json: buildContext.mode must be "production"');
  }

  const workersDir = path.join(outputDir, "workers");
  const workers = existsSync(workersDir) ? readdirSync(workersDir).filter((entry) => !entry.startsWith(".")) : [];
  if (workers.length !== 1 || workers[0] !== "default") {
    problems.push(`workers/: expected only "default", found ${JSON.stringify(workers)}`);
  }
  const workerDir = path.join(workersDir, "default");
  const config = readJson(path.join(workerDir, "worker.config.json"), problems);
  if (!config) return problems;

  if (config.name !== PREVIEW_WORKER_NAME) {
    problems.push(
      `worker name is ${JSON.stringify(config.name)}, expected "${PREVIEW_WORKER_NAME}" (was the build run with MT_DEPLOY_PROFILE=free-preview?)`,
    );
  }
  if (config.workersDev !== true) problems.push("workersDev must be true");
  if (config.previewUrls !== false) problems.push("previewUrls must be false");
  const unexpected = Object.keys(config).filter((key) => !ALLOWED_WORKER_KEYS.has(key));
  if (unexpected.length) problems.push(`unexpected Worker settings: ${unexpected.join(", ")}`);

  const inviteMode = solving === "invite";
  const expectedBindings = inviteMode ? { ...EXPECTED_BINDINGS, ...INVITE_BINDINGS } : EXPECTED_BINDINGS;
  const env = config.env ?? {};
  const bindings = Object.fromEntries(Object.entries(env).map(([name, value]) => [name, value?.type]));
  if (JSON.stringify(Object.keys(bindings).sort()) !== JSON.stringify(Object.keys(expectedBindings).sort())) {
    problems.push(
      `bindings are ${JSON.stringify(Object.keys(bindings).sort())}, expected ${JSON.stringify(Object.keys(expectedBindings).sort())}`,
    );
  }
  for (const [name, type] of Object.entries(expectedBindings)) {
    if (name in bindings && bindings[name] !== type) problems.push(`binding ${name} has type ${bindings[name]}, expected ${type}`);
  }
  if (inviteMode && bindings.INVITE_KV === "kv" && !/^[0-9a-f]{32}$/.test(String(env.INVITE_KV?.id ?? ""))) {
    problems.push("binding INVITE_KV has no KV namespace id (build with MT_INVITE_KV_ID)");
  }

  const bundleDir = path.join(workerDir, "bundle");
  const mainModule = config.manifest?.mainModule;
  if (typeof mainModule !== "string" || !mainModule) {
    problems.push("manifest.mainModule is missing");
  } else {
    const entry = path.resolve(bundleDir, mainModule);
    if (!entry.startsWith(path.resolve(bundleDir) + path.sep)) {
      problems.push(`manifest.mainModule ${JSON.stringify(mainModule)} points outside bundle/`);
    } else if (!existsSync(entry)) {
      problems.push(`entry module bundle/${mainModule} does not exist`);
    } else {
      const source = readFileSync(entry, "utf8");
      if (!DEFAULT_EXPORT.test(source)) problems.push(`entry module bundle/${mainModule} has no default export (not a Worker)`);
      for (const route of inviteMode ? [...REQUIRED_ROUTES, INVITE_ROUTE] : REQUIRED_ROUTES) {
        if (!source.includes(route)) problems.push(`entry module bundle/${mainModule} does not route ${route}`);
      }
      const siteKey = SITE_KEY_PROP.exec(source)?.[2];
      if (siteKey === undefined) {
        problems.push(`entry module bundle/${mainModule}: no build-time Turnstile site key found (turnstileSiteKey)`);
      } else if (!REAL_SITE_KEY.test(siteKey)) {
        problems.push(
          `Turnstile site key is ${siteKey ? "a test or malformed key" : "empty"}: build with NEXT_PUBLIC_TURNSTILE_SITE_KEY=<site key>`,
        );
      }
    }
  }

  const assetsDir = path.join(workerDir, "assets");
  if (!existsSync(assetsDir) || !hasFileUnder(assetsDir)) problems.push("assets/ is missing or empty");
  else if (!existsSync(path.join(assetsDir, "_next", "static"))) problems.push("assets/_next/static is missing");

  if (!PREVIEW_SOLVING_MODES.includes(solving)) {
    problems.push(`MT_PREVIEW_SOLVING must be one of ${PREVIEW_SOLVING_MODES.join(", ")}, not ${JSON.stringify(solving)}`);
  }
  const withSolving = solving === "preview" || inviteMode;
  const refused = withSolving ? TUTORING_MARKERS : [...SOLVING_MARKERS, ...TUTORING_MARKERS];
  let laterCopy = false;
  let solvingShipped = false;
  for (const file of [...codeFiles(assetsDir), ...codeFiles(bundleDir)]) {
    const source = readFileSync(file, "utf8");
    const found = refused.filter((marker) => source.includes(marker));
    if (found.length) {
      problems.push(
        withSolving
          ? `${path.relative(workerDir, file)} still contains the figure/tutoring UI (${found.join(", ")}): build with NEXT_PUBLIC_MT_SOLVING=preview`
          : `${path.relative(workerDir, file)} still contains the solving UI (${found.join(", ")}): build with NEXT_PUBLIC_MT_SOLVING=off`,
      );
    }
    if (file.startsWith(assetsDir + path.sep) && source.includes(SOLVING_LATER_MARKER)) laterCopy = true;
    if (file.startsWith(assetsDir + path.sep) && SOLVING_MARKERS.every((m) => source.includes(m))) solvingShipped = true;
  }
  if (withSolving && !solvingShipped) {
    problems.push(`MT_PREVIEW_SOLVING=${solving}, but no client asset has the solving screens (hints/next, solution/reveal)`);
  }
  const missingUrls = missingCssUrls(assetsDir);
  if (missingUrls.length) {
    problems.push(
      `${missingUrls.length} CSS url() target(s) missing from the output (e.g. fonts), first: ${missingUrls.slice(0, 3).join("; ")}`,
    );
  }
  // Everyone but invited testers must read that solving is not in the preview yet.
  if (solving !== "preview" && !laterCopy) {
    problems.push('no client asset has the "not in the preview yet" copy (lib/features.ts SOLVING_LATER_VI)');
  }

  return problems;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const outputDir = process.argv[2] ?? DEFAULT_OUTPUT_DIR;
  const problems = checkPreviewOutput(outputDir);
  const mode = process.env.MT_PREVIEW_SOLVING || "off";
  if (problems.length) {
    console.error(`Preview Build Output check FAILED (${outputDir}):\n- ${problems.join("\n- ")}`);
    process.exit(1);
  }
  console.log(
    `OK: ${outputDir} is the ${PREVIEW_WORKER_NAME} Worker (entry module, gateway and session routes, assets, ` +
      `bindings ASSETS/API_ORIGIN/API_GATEWAY_SECRET${mode === "invite" ? "/MT_INVITE_SECRET/INVITE_KV" : ""} only, ` +
      "workers.dev on, preview URLs off, real Turnstile site key, " +
      `${mode === "preview" ? "solving without figures or tutoring" : mode === "invite" ? "solving for invited browsers only, without figures or tutoring" : "no solving UI"}, every CSS url() present).`,
  );
}
