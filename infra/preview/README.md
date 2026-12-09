# Free preview hosting (prepared, not deployed)

A small, sleeping, invite-only preview on free plans. It is not a production launch and is not always available.

| Piece | Where | File |
| --- | --- | --- |
| Web Worker, frontend only (no Containers) | Cloudflare Workers Free, `*.workers.dev` | `apps/web/cloudflare.config.ts` with `MT_DEPLOY_PROFILE=free-preview`, built by `npm run build:preview` and deployed by `npm run deploy:preview` (vinext + `cf`, never Wrangler); secrets in `web.secrets.template` |
| API + embedded job worker | Render Free web service (Docker, 1 instance) | `render.yaml`, `api.env.template` |
| PostgreSQL | Supabase Free, session pooler :5432, CA-verified TLS | `services/api/scripts/preview_migrate.py` (manual migration + Data API lockdown) |
| Uploads, page images | Supabase Storage, private bucket, S3 protocol, path-style | `api.env.template` |

Fail-closed configuration:
- **API.** `DEPLOYMENT_PROFILE=free-preview` together with `ENVIRONMENT=production` adds the checks in
  `app/config.py::_free_preview_problems`. Any `REPLACE_ME` value is refused in every environment. Refusals list
  setting names and never values.
- **Gateway.** `apps/web/lib/server/origin.ts` refuses placeholder, plain-http (non-loopback), credentialed or
  path-bearing origins, and a missing secret in production. The gateway answers 503 and forwards nothing.

The steps are in `RUNBOOK.md`. Every cloud-changing step needs separate authorization.
