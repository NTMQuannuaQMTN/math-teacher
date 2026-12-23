// Regression checks for the free-preview deployment path: the profile reaches the Worker config, the preview
// scripts build and deploy with it, and deployment goes through vinext + cf (never Wrangler, which has no config
// here and fails with "Missing entry-point to Worker script or to assets directory").
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const webDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const pkg = JSON.parse(readFileSync(path.join(webDir, "package.json"), "utf8"));
const lock = JSON.parse(readFileSync(path.join(webDir, "package-lock.json"), "utf8"));

let importCount = 0;
async function workerConfigFor(profile) {
  const saved = process.env.MT_DEPLOY_PROFILE;
  if (profile === undefined) delete process.env.MT_DEPLOY_PROFILE;
  else process.env.MT_DEPLOY_PROFILE = profile;
  try {
    // A fresh module instance per call: the profile is read when the config module is evaluated.
    const url = new URL(`../cloudflare.config.ts?profile-test=${importCount++}`, import.meta.url);
    return (await import(url.href)).default.worker;
  } finally {
    if (saved === undefined) delete process.env.MT_DEPLOY_PROFILE;
    else process.env.MT_DEPLOY_PROFILE = saved;
  }
}

test("MT_DEPLOY_PROFILE=free-preview selects the preview Worker identity", async () => {
  const worker = await workerConfigFor("free-preview");
  assert.equal(worker.name, "math-teacher");
  assert.equal(worker.workersDev, true);
  assert.equal(worker.previewUrls, false);
  assert.deepEqual(Object.keys(worker.env).sort(), ["API_GATEWAY_SECRET", "API_ORIGIN", "ASSETS"]);
  assert.equal(worker.containers, undefined);
});

test("without the profile the production Worker name is kept", async () => {
  assert.equal((await workerConfigFor(undefined)).name, "math-tutor-web");
  assert.equal((await workerConfigFor("something-else")).name, "math-tutor-web");
});

test("build:preview builds with the preview profile, without the solving UI unless asked, and then checks the output", () => {
  const script = pkg.scripts["build:preview"];
  assert.match(
    script,
    /^MT_DEPLOY_PROFILE=free-preview NEXT_PUBLIC_MT_SOLVING=\$\{MT_PREVIEW_SOLVING:-off\} vite build && npm run check:preview-output$/,
  );
  // npm runs scripts with sh: unset (or empty) MT_PREVIEW_SOLVING means "off"; the output check validates the value.
  const expand = (value) =>
    execFileSync("sh", ["-c", 'printf %s "${MT_PREVIEW_SOLVING:-off}"'], {
      env: value === undefined ? { PATH: process.env.PATH } : { PATH: process.env.PATH, MT_PREVIEW_SOLVING: value },
    }).toString();
  assert.equal(expand(undefined), "off");
  assert.equal(expand(""), "off");
  assert.equal(expand("preview"), "preview");
  assert.match(pkg.scripts["check:preview-output"], /check-preview-output\.mjs/);
  assert.match(pkg.scripts["check:preview-output"], /check-bundle-secrets\.mjs \.cloudflare\/output\/v0\/workers\/default\/assets/);
});

test("deploy:preview re-checks the output and deploys the prebuilt preview with vinext + cf only", () => {
  const script = pkg.scripts["deploy:preview"];
  assert.match(
    script,
    /^npm run check:preview-output && MT_DEPLOY_PROFILE=free-preview vinext-cloudflare deploy --skip-build$/,
  );
  // No cache warming, traffic-aware pre-rendering, remote modes or Wrangler environments.
  assert.doesNotMatch(script, /--(warm-cache|experimental-tpr|preview|env|name)\b/);
});

test("no script uses Wrangler, and the deployment tool is cf via cloudflare.config.ts", () => {
  for (const [name, script] of Object.entries(pkg.scripts)) assert.doesNotMatch(script, /wrangler/, name);
  assert.ok(existsSync(path.join(webDir, "cloudflare.config.ts")), "vinext picks cf only when cloudflare.config.ts exists");
  for (const file of ["wrangler.toml", "wrangler.json", "wrangler.jsonc"]) {
    assert.equal(existsSync(path.join(webDir, file)), false, `${file} must not exist (deployment uses cf)`);
  }
});

test("the lockfile pins every build and deploy tool, so CI installs them with npm ci", () => {
  for (const name of ["vite", "vinext", "@vinext/cloudflare", "@cloudflare/vite-plugin", "cf"]) {
    assert.ok(lock.packages?.[`node_modules/${name}`]?.version, `${name} missing from package-lock.json`);
  }
  assert.equal(lock.packages?.["node_modules/wrangler"], undefined, "wrangler is not a dependency of this app");
});
