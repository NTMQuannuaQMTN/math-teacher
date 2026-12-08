# Free preview deployment runbook (Cloudflare Workers Free + Render Free + Supabase Free)

**Status: not executed.** Nothing in this file has been run against any account. Every step that creates, changes
or publishes something in the cloud is marked **⛔ FUTURE — needs separate authorization**. Do not run those steps
because this file exists: each needs the owner's explicit go-ahead at the time.

Facts about the free plans were checked against the official documentation on 2026-12-08. The links and quotes
are in the preparation report's `docs/DOCS-CONSULTED.md`. Re-check them before deploying, because free plans change.

```
Browser ─► math-tutor-web-preview  (Cloudflare Worker, Workers Free, *.workers.dev)
             │  static assets (free)   /api/session, /api/v1/*  → fetch(API_ORIGIN) + X-Gateway-Secret
             ▼
           math-tutor-api-preview      (Render Free web service, Docker, 1 instance, 0.1 CPU / 512 MB, sleeps)
             FastAPI + embedded job worker (services/api/Dockerfile)
             ├─► Supabase Postgres  — session pooler :5432 (IPv4), TLS verified against the Supabase CA
             ├─► Supabase Storage   — S3 protocol, PRIVATE bucket, server-only keys, path-style
             └─► SoCLaaS            — a separate preview key with its own spending limit
```

## 0. Decisions the owner must make first

| Decision | Why it matters |
| --- | --- |
| Who may use the preview (invite-only testers, not the public) | It is a sleeping, single-instance service on free plans. It is **not** always available, and must not be described as such. |
| Accept the sleep behaviour (§8) | The first request after 15 idle minutes waits about 1 minute. A solve can be lost if every tab is closed during it. |
| A **separate** SoCLaaS key for the preview, with a provider-side spending limit | The app's SGD 10/day budget still applies on top of it. Never reuse the development key, and never reuse the earlier SGD 1.00 evaluation allowance. |
| Which code goes out | This branch only prepares hosting. The fabricated-targets fix is a separate review. Do not merge it as part of the deployment. |
| Cloudflare Access for `/admin` | Production settings require `CF_ACCESS_TEAM_DOMAIN`/`CF_ACCESS_AUDIENCE`. A Zero Trust free plan exists, but its seat limit was not stated on the pages consulted, so check it. |
| A Supabase region close to the users (e.g. ap-southeast-1 Singapore) and Render region `singapore` | Latency between the API and the database on every query. |

## 1. Local checks before anything remote (safe, no accounts)

```bash
cd services/api && uv run pytest -q tests/test_free_preview_config.py          # fail-closed config, blueprint shape
cd apps/web && MT_DEPLOY_PROFILE=free-preview npm run build:vinext \
  && node scripts/check-bundle-secrets.mjs .cloudflare/output/v0/workers/default/assets \
  && npm run test:unit
docker build -t math-tutor-api:preview services/api
```

`.cloudflare/output/v0/workers/default/worker.config.json` must name `math-tutor-web-preview` and contain only
the `ASSETS`, `API_ORIGIN` and `API_GATEWAY_SECRET` bindings: no containers and no Durable Objects.

## 2. Supabase project ⛔ FUTURE — needs separate authorization

1. Create one Free project in the chosen region. Store the database password in a password manager, not in a file
   in the repository.
2. **Database → Settings → SSL Configuration:** turn on *Enforce SSL on incoming connections*. Then *Download
   certificate* and keep it outside the repository (`*.crt` is git-ignored under `infra/preview/`).
3. **Data API:** in the Data API integration, turn **Enable Data API** off. The app never uses it; it talks to
   Postgres directly. The migration script also enables RLS and revokes the API roles' grants on every `public`
   table (§3), so the tables stay closed even if the API is turned back on.
4. **Connect** dialog: copy the **session pooler** host (`aws-<n>-<region>.pooler.supabase.com`, port **5432**)
   and user (`postgres.<project_ref>`). Do **not** use the transaction pooler (6543): it drops prepared statements
   and session state, and the API refuses it in the free-preview profile. Do not use the direct host either: it is
   IPv6-only on Free, and Render's IPv6 support isn't documented.
5. **Storage:** create a bucket `math-tutor-preview` with **Public bucket OFF**. Set a file size limit of 20 MB to
   match the app's `MAX_UPLOAD_BYTES` (the Free limit is 50 MB). Add **no** storage policies for `anon` or
   `authenticated`.
6. **Storage → S3:** enable the S3 connection, then note the endpoint
   (`https://<project_ref>.storage.supabase.co/storage/v1/s3`) and the region. Generate an S3 access key pair.
   These keys bypass RLS and have full storage access, so they go **only** into Render's secret settings and never
   to the browser or the web Worker.

## 3. Database migration (manual; Render Free has no pre-deploy command or shell) ⛔ FUTURE — needs separate authorization

Run this from the operator's machine in a clean shell. The script reads only the two `PREVIEW_*` variables, never
`.env`:

```bash
cd services/api
export PREVIEW_DATABASE_URL='postgresql+asyncpg://postgres.<ref>:<password>@<pooler-host>:5432/postgres'
export PREVIEW_DATABASE_CA=/secure/path/supabase-ca.crt
uv run python scripts/preview_migrate.py --sql | less                 # review the SQL first; no connection
uv run python scripts/preview_migrate.py --confirm-host <pooler-host> --current     # connects; changes nothing
uv run python scripts/preview_migrate.py --confirm-host <pooler-host>               # migrate + lockdown
unset PREVIEW_DATABASE_URL PREVIEW_DATABASE_CA
```

- The script refuses to run on placeholders, on port 6543, on `ssl=`/`sslmode=` in the URL, without the CA file,
  or when `--confirm-host` doesn't match the URL's host. The certificate chain and the host name are both verified
  (the equivalent of `verify-full`).
- The script exits non-zero unless the database is at `head`, **every** `public` table has RLS, and the
  `anon`/`authenticated`/`service_role` roles hold no grants. The app connects as the table owner, so RLS does not
  restrict it.
- Run it **before** deploying a version whose migrations are newer than the database. Migrations never run on
  container start.
- **Rollback:** there are no automated down-migrations in this procedure. For a preview, the rollback is to redeploy
  the previous image against the same schema, or to recreate the empty preview project. Take a `pg_dump` first if
  the preview data matters.

## 4. Render web service ⛔ FUTURE — needs separate authorization

1. **Repository access:** Render deploys from a Git repository. Giving Render access to a repository (or creating
   one) is itself a publishing decision for the owner. Use a private repository and leave automatic deploys off.
2. Create the service from the Blueprint `infra/preview/render.yaml`. Render's default Blueprint path is
   `render.yaml` at the repository root: if setting a custom path isn't offered, copy the file to the root on the
   deploy branch. Check the result in the Dashboard before applying. It should be: **Free** plan, **Docker**,
   `rootDir: services/api`, **1** instance, health check **/health**, auto-deploy **off**, no disk, no database,
   no worker.
3. Enter every `sync: false` value in the Dashboard (see `api.env.template`):
   - `DATABASE_URL`: the session pooler URL from §2.4, with **no** `ssl=` parameter;
   - `DATABASE_SSL_ROOT_CERT_PEM`: the CA file's text (literal `\n` escapes are accepted);
   - `GATEWAY_SECRET`: `openssl rand -hex 32`, the same value as the web Worker's `API_GATEWAY_SECRET`;
   - `TURNSTILE_SECRET_KEY`, `CF_ACCESS_TEAM_DOMAIN`, `CF_ACCESS_AUDIENCE` and `ADMIN_EMAILS` (a JSON list);
   - `SOCLAAS_API_KEY` (the preview key), `MODEL_CATALOG_JSON` (minified `config/models.json` with prices) and
     `FX_USD_TO_SGD`;
   - `S3_ENDPOINT_URL`, `S3_REGION`, `S3_ACCESS_KEY_ID` and `S3_SECRET_ACCESS_KEY` from §2.6.

   The API **refuses to start** if any `REPLACE_ME` value is left, if TLS isn't verified, or if storage isn't the
   https Supabase endpoint with path-style addressing. The error lists the names of the problem settings and never
   their values.
4. Deploy manually. Render injects env vars as Docker build args, but the Dockerfile declares no `ARG`, so nothing
   is baked into the image.
5. Smoke test, from a terminal (it does not wake the service needlessly): `curl https://<service>.onrender.com/health`
   should return `{"status":"ok",…}`. `/ready` without the gateway secret should return **403**.

## 5. Web Worker on Workers Free ⛔ FUTURE — needs separate authorization

This project uses the typed `cloudflare.config.ts`, so `vinext-cloudflare deploy` deploys with the `cf` CLI
(`apps/web/node_modules/.bin/cf`). Wrangler is not installed here.

```bash
cd apps/web
npx cf auth login                        # or CLOUDFLARE_API_TOKEN with Workers-edit permission only
MT_DEPLOY_PROFILE=free-preview NEXT_PUBLIC_TURNSTILE_SITE_KEY=<site key> npm run build:vinext
node scripts/check-bundle-secrets.mjs .cloudflare/output/v0/workers/default/assets
MT_DEPLOY_PROFILE=free-preview npx vinext-cloudflare deploy --skip-build --dry-run   # validates only
MT_DEPLOY_PROFILE=free-preview npx vinext-cloudflare deploy --skip-build
# Then add the two secrets to the Worker math-tutor-web-preview (Dashboard → Worker → Settings → Variables and
# Secrets, type "Secret"; or `npx cf workers secrets update <name>`, see its --help for the Worker/account flags):
#   API_ORIGIN          = https://<service>.onrender.com
#   API_GATEWAY_SECRET  = the Render GATEWAY_SECRET value
```

- Changing a secret deploys a new version immediately. Until both secrets are set, the gateway answers
  **503 `gateway_not_configured`** and never forwards anything, so share the URL only afterwards.
- Unverified here: whether `MT_DEPLOY_PROFILE` reaches the config at deploy time exactly as it does at build time.
  The dry-run and the Dashboard must show the Worker name `math-tutor-web-preview`. If they don't, stop.
- The gateway refuses a `REPLACE_ME` origin, a plain-http non-loopback origin, an origin with a path or
  credentials, and a missing secret.
- **Never** deploy `infra/cloudflare/api-worker` for the preview. It uses Cloudflare Containers, which need Workers
  Paid.
- Turnstile: create a widget whose hostname is the `*.workers.dev` hostname (Free: 20 widgets, 10 hostnames each).

## 6. Verify the preview (with authorization; uses the preview SoCLaaS budget)

1. The site loads and Turnstile appears once. The `mt_session` cookie is HttpOnly, Secure and SameSite=Lax.
2. Upload → review → confirm → solve → hints → reveal. Withheld results show no parts or hints (unchanged
   behaviour).
3. From another browser profile, the first profile's document, page image and solution URLs return 404.
4. `curl https://<service>.onrender.com/api/v1/documents` without the secret returns 403.
5. In the Supabase Storage UI, the bucket shows as private. Object URLs are not publicly readable.
6. In Cloudflare: the Worker's CPU-time metrics. The Free limit is **10 ms per request**, and the local question
   page render took about 13 ms wall time (indicative only). Watch for Error 1102.

## 7. Turning the preview off ⛔ FUTURE — needs separate authorization

Suspend the Render service. Then delete the Worker (or disable `workers.dev`), revoke the S3 keys, and pause or
delete the Supabase project. Finally, revoke the preview SoCLaaS key.

## 8. What sleeping, restarts and the free limits mean for users

| Situation | Effect (validated locally unless noted) |
| --- | --- |
| No inbound request for 15 min (Render docs) | The instance stops. The next request waits about 1 min (docs). Locally, boot at 0.1 CPU took about 23 s to the first `/health`. |
| A solve is running and the student keeps the page open | The page polls every 2.5 s (real user traffic), so the instance stays awake. No keep-alive pings are added, and none should be. |
| A solve is running and every tab is closed | After 15 min without requests the instance stops mid-solve. The job stays `running` until the reaper's threshold (`JOB_TIMEOUT_SECONDS + 60` = 51 min), then becomes **failed (`worker_timeout`)**. Solve jobs have `max_attempts=1`, so the student must ask again (drill R3). |
| Deploy, restart or spin-down with a short job running | SIGTERM now reaches uvicorn (fixed `exec` in the CMD). The worker gets up to 30 s and a short job finishes (drill R2). |
| Restart, sleep or redeploy (data) | Sessions, documents, page images (Supabase Storage), solutions, budgets and rate limits all persist (drill R1). The container filesystem is ephemeral and nothing depends on it. |
| Memory | 512 MB instance: idle after start about 160 MiB; peak during OCR + solve with `WORKER_CONCURRENCY=1` about 270 MiB locally. Real model replies and larger PDFs were not measured. |
| CPU 0.1 | Local SymPy verification of a trivial fixture solve took about 30 s, against about 4 s at 1 CPU. Real solves are dominated by model time, but verification-heavy problems will be slower than in development. |
| 750 instance-hours per month per workspace (Render) | One always-awake instance uses about 720 h. One service fits, but a second free service in the same workspace would not. |
| Workers Free: 100,000 requests/day; every non-static request runs the Worker | Polling during one 40-min solve is about 960 requests. When the limit is hit, Cloudflare returns errors (1027) until midnight UTC. |
| Supabase Free: paused after 1 week of inactivity; 500 MB DB; 1 GB storage | A paused project makes the API's `/ready` report database false, and requests fail until it is restored in the Dashboard. |
