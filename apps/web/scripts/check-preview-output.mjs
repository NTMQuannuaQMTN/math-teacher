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
// Usage: node scripts/check-preview-output.mjs [output dir, default .cloudflare/output/v0]
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const PREVIEW_WORKER_NAME = "math-tutor-web-preview";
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
const DEFAULT_EXPORT = /export\s*\{[^}]*\bas\s+default\b[^}]*\}|export\s+default\b/;

function readJson(file, problems) {
  try {
    return JSON.parse(readFileSync(file, "utf8"));
  } catch (error) {
    problems.push(`${file}: missing or not valid JSON (${error.code ?? error.name})`);
    return undefined;
  }
}

function hasFileUnder(dir) {
  for (const entry of readdirSync(dir)) {
    const full = path.join(dir, entry);
    if (statSync(full).isDirectory() ? hasFileUnder(full) : true) return true;
  }
  return false;
}

/** Returns a list of problems (empty when the output is the expected preview Worker). Never throws for bad output. */
export function checkPreviewOutput(outputDir = DEFAULT_OUTPUT_DIR) {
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

  const env = config.env ?? {};
  const bindings = Object.fromEntries(Object.entries(env).map(([name, value]) => [name, value?.type]));
  if (JSON.stringify(Object.keys(bindings).sort()) !== JSON.stringify(Object.keys(EXPECTED_BINDINGS).sort())) {
    problems.push(
      `bindings are ${JSON.stringify(Object.keys(bindings).sort())}, expected ${JSON.stringify(Object.keys(EXPECTED_BINDINGS).sort())}`,
    );
  }
  for (const [name, type] of Object.entries(EXPECTED_BINDINGS)) {
    if (name in bindings && bindings[name] !== type) problems.push(`binding ${name} has type ${bindings[name]}, expected ${type}`);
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
      for (const route of REQUIRED_ROUTES) {
        if (!source.includes(route)) problems.push(`entry module bundle/${mainModule} does not route ${route}`);
      }
    }
  }

  const assetsDir = path.join(workerDir, "assets");
  if (!existsSync(assetsDir) || !hasFileUnder(assetsDir)) problems.push("assets/ is missing or empty");
  else if (!existsSync(path.join(assetsDir, "_next", "static"))) problems.push("assets/_next/static is missing");

  return problems;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const outputDir = process.argv[2] ?? DEFAULT_OUTPUT_DIR;
  const problems = checkPreviewOutput(outputDir);
  if (problems.length) {
    console.error(`Preview Build Output check FAILED (${outputDir}):\n- ${problems.join("\n- ")}`);
    process.exit(1);
  }
  console.log(
    `OK: ${outputDir} is the ${PREVIEW_WORKER_NAME} Worker (entry module, gateway and session routes, assets, ` +
      "bindings ASSETS/API_ORIGIN/API_GATEWAY_SECRET only, workers.dev on, preview URLs off).",
  );
}
