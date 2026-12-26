import { bindings, defineConfig, defineWorker } from "cf/config";

// Web Worker (vinext). Values for secrets come from .dev.vars locally and Worker secrets (Dashboard) in production.
// Deployed by vinext-cloudflare with the cf CLI from the Build Output, never by Wrangler (no Wrangler config here).
// ADMIN_DEV_TOKEN is deliberately not declared: production admin access goes through Cloudflare Access.
//
// MT_DEPLOY_PROFILE=free-preview builds the frontend-only preview Worker for Workers Free: a separate Worker name,
// served on workers.dev, with API_ORIGIN pointing at the Render Free web service (infra/preview/README.md). It never
// declares Containers or Durable Objects (those need Workers Paid; see infra/cloudflare/api-worker).
const preview = process.env.MT_DEPLOY_PROFILE === "free-preview";
// Invite-only solving (NEXT_PUBLIC_MT_SOLVING=invite, lib/server/invite.ts) adds the invite secret and the KV namespace
// that counts invited solves. Its id comes from MT_INVITE_KV_ID at build time; without it the build fails rather than
// ship an invite build whose limits cannot work.
const invite = process.env.NEXT_PUBLIC_MT_SOLVING === "invite";
const inviteKvId = process.env.MT_INVITE_KV_ID?.trim();
if (invite && !/^[0-9a-f]{32}$/.test(inviteKvId ?? "")) {
  throw new Error("NEXT_PUBLIC_MT_SOLVING=invite needs MT_INVITE_KV_ID (the KV namespace id, 32 hex characters)");
}

export default defineConfig({
  worker: defineWorker({
    name: preview ? "math-teacher" : "math-tutor-web",
    ...(preview ? { workersDev: true, previewUrls: false } : {}),
    entrypoint: "vinext/server/fetch-handler",
    compatibilityDate: "2026-10-20",
    compatibilityFlags: ["nodejs_compat"],
    assets: {
      htmlHandling: "none",
      notFoundHandling: "none",
      runWorkerFirst: ["/*", "!/_next/static/*", "!/*/_next/static/*"],
    },
    env: {
      ASSETS: bindings.assets(),
      // Origin of the Python API: the API Worker (Cloudflare Container front), or the Render service in free-preview.
      API_ORIGIN: bindings.secret(),
      // Shared secret checked by FastAPI (GATEWAY_SECRET) so the API cannot be called around this gateway.
      API_GATEWAY_SECRET: bindings.secret(),
      ...(invite
        ? {
            // The invite code itself (at least 32 random bytes); rotate it to revoke every invite.
            MT_INVITE_SECRET: bindings.secret(),
            // Daily count of invited solves (MAX_SOLVES_PER_DAY).
            INVITE_KV: bindings.kv({ id: inviteKvId }),
          }
        : {}),
    },
  }),
});
