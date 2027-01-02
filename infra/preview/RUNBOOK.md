# Free preview deployment runbook (Cloudflare Workers Free + Render Free + Supabase Free)

**Status: not executed.** Nothing in this file has been run against any account. Every step that creates, changes
or publishes something in the cloud is marked **⛔ FUTURE — needs separate authorization**. Do not run those steps
because this file exists: each needs the owner's explicit go-ahead at the time.

Facts about the free plans were checked against the official documentation on 2026-12-08. The links and quotes
are in the preparation report's `docs/DOCS-CONSULTED.md`. Re-check them before deploying, because free plans change.

```
Browser ─► math-teacher  (Cloudflare Worker, Workers Free, *.workers.dev)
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
cd apps/web && npm ci && npm run test:unit \
  && npm run build:preview                 # MT_DEPLOY_PROFILE=free-preview vite build, then check:preview-output
MT_DEPLOY_PROFILE=free-preview npm run deploy:vinext -- --skip-build --dry-run   # local checks only, uploads nothing
docker build -t math-tutor-api:preview services/api
```

`npm run check:preview-output` (`scripts/check-preview-output.mjs`, run by `build:preview` and again by
`deploy:preview`) refuses the output unless `.cloudflare/output/v0` holds exactly one Worker:
- named `math-teacher`, with `workersDev: true` and `previewUrls: false`;
- built in production mode, not Preview mode;
- with only the `ASSETS`, `API_ORIGIN` and `API_GATEWAY_SECRET` bindings, and no containers, Durable Objects or routes;
- with an entry module that exists, default-exports the Worker, and routes `/api/session` and `/api/v1/:path+`;
- with non-empty static assets.

It then runs the client-asset secret scan.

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
(`apps/web/node_modules/.bin/cf`): it runs `cf deploy --prebuilt`, which uploads the Build Output in
`.cloudflare/output/v0` exactly as built. **Wrangler is not used and not installed.** There is no Wrangler config
in `apps/web`, so `npx wrangler deploy` (the Workers Builds default) downloads the latest Wrangler and fails with
`Missing entry-point to Worker script or to assets directory`. Do not add a Wrangler config, a dummy entry point
or an assets-only deployment to silence it: use the commands below.

The Worker name comes from the Build Output, which is why `MT_DEPLOY_PROFILE=free-preview` must be set **at build
time**. `build:preview` and `deploy:preview` set it themselves and refuse output whose name is not
`math-teacher`. `build:preview` also sets `NEXT_PUBLIC_MT_SOLVING=off` (unless `MT_PREVIEW_SOLVING=preview`, §10), which
leaves the solving, hint and step-checking screens out of the preview (they are not offered there yet). `check:preview-output` refuses output that still contains
them, and output whose Turnstile site key is empty or a Cloudflare test key.

### 5a. From a local machine

```bash
cd apps/web
npm ci
npx cf auth login                        # or CLOUDFLARE_API_TOKEN (Workers edit only) + CLOUDFLARE_ACCOUNT_ID
NEXT_PUBLIC_TURNSTILE_SITE_KEY=<site key> npm run build:preview
npm run deploy:preview -- --dry-run      # local checks only; uploads nothing
npm run deploy:preview                   # check:preview-output, then vinext-cloudflare deploy --skip-build
```

### 5b. From Workers Builds (Git-connected Worker)

Make these settings by hand in the Dashboard: Workers & Pages → `math-teacher` → Settings → Build.
The connected Worker must be named **`math-teacher`** (the same name as in the Build Output).

| Field | Value |
| --- | --- |
| Git branch (production) | A dedicated branch that only receives reviewed preview releases (e.g. `deploy/free-preview`), not a working branch. |
| Root directory | `apps/web` (dependencies install from `apps/web/package-lock.json` with npm, devDependencies included) |
| Build command | `npm run build:preview` |
| Deploy command | `npm run deploy:preview` (replaces the default `npx wrangler deploy`) |
| Builds for non-production branches | **Disabled.** Its default Preview command (`npx wrangler preview`) would fail the same way, and other branches must not upload Previews or versions to this Worker. Cloudflare's docs require a custom Preview command to call `npx wrangler preview` or `npx cf previews deploy`, both of which upload, so there is no check-only alternative: keep it off. |
| Build watch paths | Leave the default. Narrowing it to `apps/web` would skip API-only commits, but the pattern syntax was not verified here. |
| Build variables | `NEXT_PUBLIC_TURNSTILE_SITE_KEY=<site key>`; `NODE_VERSION=22.23.4` (the version this was validated on and one of the two the build image preinstalls; the default, Node 24.22.1, is untested here). Do **not** set `NODE_ENV=production`: the build needs devDependencies. |

The two runtime secrets are set on the Worker itself (Settings → Variables and Secrets), not as build variables:

```
API_ORIGIN          = https://<service>.onrender.com
API_GATEWAY_SECRET  = the Render GATEWAY_SECRET value
```

Unverified (no cloud test was authorized):
- Whether Workers Builds passes credentials that `cf` accepts to a non-Wrangler deploy command. `cf` reads
  `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`. If the first build fails to authenticate, add a token
  scoped to *Workers Scripts: Edit* on this account as the build variable `CLOUDFLARE_API_TOKEN` (type Secret),
  and the account id as `CLOUDFLARE_ACCOUNT_ID`.
- That the hosted build, with the hosted Node version, produces the same output. `check:preview-output` runs inside
  the hosted build and stops the deploy if it does not.

### 5c. After either path

- Changing a secret deploys a new version immediately. Until both secrets are set, the gateway answers
  **503 `gateway_not_configured`** and never forwards anything, so share the URL only afterwards.
- The Dashboard must show the Worker `math-teacher` with only the `ASSETS` binding and the two secrets.
  If it shows anything else, stop.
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
| First request after a sleep (live 2026-12-29: Render's edge answers 502 at once for about 40–60 s) | The web gateway waits it out (`apps/web/lib/server/upstream-retry.ts`): pauses of 1, 2, 4, 8, 8 … s, and no new attempt after 90 s. GETs retry edge 502/503/504, timeouts and dropped connections. Session creation, uploads and solves are resent only on an edge 502/503, meaning a reply without Render's `x-render-origin-server` header and not JSON, so the app never saw the request. 4xx and the app's own errors are never retried. After 4 s the start panel shows "Đang khởi động máy chủ, vui lòng chờ…". |
| The landing page wakes the API early (`GET /api/wake`, no session needed) | The Worker limits it (`apps/web/lib/server/wake-limit.ts`): one wake per 10 min for all visitors, 24 a day in total, 6 a day per address (UTC), then 429 with `Retry-After`. So this route can keep the instance awake for about 6 h a day at most. The interval and total are in `INVITE_KV` (key `wake:<date>`) in an invite build, otherwise per Worker isolate. A refused wake only costs the head start: the session request still wakes the API. |
| A solve is running and the student keeps the page open | The page polls every 2.5 s (real user traffic), so the instance stays awake. No keep-alive pings are added, and none should be. |
| A solve is running and every tab is closed | After 15 min without requests the instance stops mid-solve. The job stays `running` until the reaper's threshold (`JOB_TIMEOUT_SECONDS + 60` = 51 min), then becomes **failed (`worker_timeout`)**. Solve jobs have `max_attempts=1`, so the student must ask again (drill R3). |
| Deploy, restart or spin-down with a short job running | SIGTERM now reaches uvicorn (fixed `exec` in the CMD). The worker gets up to 30 s and a short job finishes (drill R2). |
| Restart, sleep or redeploy (data) | Sessions, documents, page images (Supabase Storage), solutions, budgets and rate limits all persist (drill R1). The container filesystem is ephemeral and nothing depends on it. |
| Memory | 512 MB instance: idle after start about 160 MiB; peak during OCR + solve with `WORKER_CONCURRENCY=1` about 270 MiB locally. Real model replies and larger PDFs were not measured. |
| CPU 0.1 | Local SymPy verification of a trivial fixture solve took about 30 s, against about 4 s at 1 CPU. Real solves are dominated by model time, but verification-heavy problems will be slower than in development. |
| 750 instance-hours per month per workspace (Render) | One always-awake instance uses about 720 h. One service fits, but a second free service in the same workspace would not. |
| Workers Free: 100,000 requests/day; every non-static request runs the Worker | Polling during one 40-min solve is about 960 requests. When the limit is hit, Cloudflare returns errors (1027) until midnight UTC. |
| Supabase Free: paused after 1 week of inactivity; 500 MB DB; 1 GB storage | A paused project makes the API's `/ready` report database false, and requests fail until it is restored in the Dashboard. |

## 9. Scope, retention and spending in the preview (enforced in code)

| Rule | Where it is enforced |
| --- | --- |
| **OCR and review only, until the release gate opens.** Solving, hints and full solutions are off; the geometry figure ("Vẽ hình", a paid formalize call) and tutoring are always off (later phases). | API: under `DEPLOYMENT_PROFILE=free-preview` the 4 solving routes answer 403 `feature_disabled` unless `PREVIEW_SOLVING_ENABLED=true` **and** the release gate is open (`app/solvers/release_gate.py`, `details.gate` says why not); the 8 figure/tutoring routes always answer 403 (`Settings.tutoring_available`). The worker fails queued `solve_question` jobs under the same gate and `figure_question` jobs always, without a model call. Web: the default preview build leaves every such screen out and its gateway refuses the same paths (`lib/features.ts refusedByThisBuild`). See §10. |
| **Session-only uploads.** Ending the session ("Kết thúc phiên và xoá dữ liệu") deletes the guest's files under `users/<id>/`, every row made from them and their OCR cache entries. Guests whose sessions expired or were revoked are purged by the maintenance pass (every 60 s while awake; after a sleep, on the next wake-up). A guest with a queued or running job is purged once the job ends. | `app/documents/retention.py`, called by `POST /auth/logout` and `Worker.maintenance_once`. The web gateway clears the cookie only after the API confirmed the logout. Kept: the anonymous cost ledger (`llm_calls.user_id` → NULL), daily totals, rate-limit counters (1 day). |
| **Sessions last at most 30 days** (the landing page says so). | `SESSION_TTL_DAYS` above 30 is refused under the free-preview profile. |
| **≤ SGD 50 per month in total.** Hosting is on free plans (Render, Supabase or R2, Workers, Turnstile, Access), so the model spending is the total. | `MONTHLY_BUDGET_SGD` defaults to **45** under the free-preview profile (calendar month in `BUDGET_TIMEZONE`); a value above 50 is refused. It applies on top of `DAILY_BUDGET_SGD` (10) and `PER_USER_DAILY_BUDGET_SGD` (1.00 on Render). When the month's ceiling is reached, every model call is refused with `monthly_budget_exceeded` until the 1st. |

The ceilings count the app's catalogue prices at `FX_USD_TO_SGD`. They cannot see spending on the same SoCLaaS key
from elsewhere (the preview currently uses the development key), or a provider price change that is not yet in the
catalogue.

## 10. Solving in the preview: the release gate ⛔ FUTURE — needs a passed evaluation and separate authorization

Solving opens only when **all** of these hold. Each is enforced in code; none is a setting alone.

1. **A held-out evaluation of the exact solving code passed the bar.** `scripts/preview_gate.py` defines the frozen
   set (`benchmarks/splits/preview-v1.json`: 23 unexposed, non-geometry items of the v1 test split, 13 with a
   machine-checkable answer, each hashed) and the metrics; `app/solvers/release_gate.Bar` holds the bar (a proposal
   for the owner to confirm before the first gated run: ≥ 20 items, ≤ 10% lost to the provider, **0 wrong lessons
   labelled verified**, ≤ 1 wrong answer shown at all, ≥ 50% of answer items shown with the right answer, ≥ 90% of
   shown lessons correct from start to end by a teacher's review, p50 ≤ 300 s, p90 ≤ 900 s, mean ≤ SGD 0.15/solve).
   The run is paid: worst case 23 × `QUESTION_BUDGET_SGD` = SGD 6.90 (`preview_gate.py --estimate`).
   ```bash
   cd services/api
   uv run python scripts/evaluate.py --run gate-1 --set preview-v1 --final-test --concurrency 2 --stop-at-sgd 8
   uv run python scripts/preview_gate.py --review-sheet gate-1        # a teacher grades every shown lesson
   uv run python scripts/preview_gate.py --report gate-1 --review ../../benchmarks/results/eval-gate-1.review.csv
   uv run python scripts/preview_gate.py --write-gate gate-1 --review … --reviewer "…"   # writes release_gate.json
   ```
   The record names the code fingerprint, `PIPELINE_VERSION`, the solve settings and the `fast`/`reasoning` models.
   The API recomputes the bar from the stored metrics; any later change to the solving code, a solve setting or a
   model closes the gate again. Commit `app/solvers/release_gate.json`, then rebuild the API image.
2. **`PREVIEW_SOLVING_ENABLED=true`** on the Render service (env change: owner only).
3. **A web build that ships solving:** `MT_PREVIEW_SOLVING=preview npm run build:preview` (and the same variable for
   `deploy:preview`, whose output check needs it). It ships solve, hints and the full solution with the
   "Đã kiểm chứng" / "Tham khảo — chưa kiểm chứng đầy đủ" label; never the figure panel or the tutor.

What students then get, and the limits (free-preview defaults, refused above their ceilings):

| Rule | Where |
| --- | --- |
| Algebra, number theory and combinatorics only; geometry answers 403 `topic_not_available` before any model call. | `solvers/service.request_solve` |
| One label first: **verified** only for an accepted attempt whose every answer a tool checked exactly, whose exact text the examiner reviewed, and whose problem text is not in doubt; otherwise **best effort** with the reasons. A question confirmed unchanged over OCR doubts keeps an `ocr_doubt_confirmed` flag, so its solutions are never verified. | `verification/trust.py`, `documents/service._kept_ocr_doubt` |
| `RATE_LIMIT_SOLVES_PER_DAY` = 3 new solves per student per UTC day (≤ 5). Cached answers do not count. | `routes.solve_question` |
| `SOLVING_DAILY_BUDGET_SGD` = 1.00 for all students together (≤ 1.50): a new solve is refused (402 `solving_budget_exceeded`) before it is queued when spent + reserved "solve" calls + `QUESTION_BUDGET_SGD` × (queued/running solves + 1) would pass it. At most 3 solves are in flight. | `billing/budget.admit_solve` |
| `QUESTION_BUDGET_SGD` ≤ 0.30. | `config._free_preview_problems` |

Budget plan (`scripts/solve_cost_model.py`, 2026-12 live costs, 8 non-geometry solves, mean SGD 0.093): about 10 fresh
solves a day and 300 a month at typical cost (57 if every solve cost the cap and OCR its worst case), about 1 fresh
solve per user per month for 300 users. Four students using their whole daily limit use up the day. Long solves and
Render Free: a solve keeps the instance awake only while its page polls (§8); the 2026-12 runs took up to 16 min.


## 11. Invite-only solving (owner testing) — the public gate stays closed

For the owner to try solving before the release gate (§10) passes, without opening it to anyone else. `release_gate.json`
stays closed and `PREVIEW_SOLVING_ENABLED` is untouched. The Worker decides who reaches the solving routes
(`apps/web/lib/server/invite.ts`, gateway `app/api/v1/[...path]/route.ts`) and sends `X-Solving-Invite: 1` for a verified
invite. The API (`api/deps.invited_solving`) accepts that header only under the free-preview profile with
`GATEWAY_SECRET` set (only the Worker can then call it), and marks the queued job so the job worker runs it. All API
limits of §10 still apply.

- **Public:** the build ships the solving screens but shows them only to an invited browser. Everyone else sees the
  "not in the preview yet" copy; the gateway answers solve/solution/hints with 403 `feature_disabled` before any call
  reaches the API (no model spend). `/api/invite` is 404 in every other build.
- **Invite:** the code is the Worker secret `MT_INVITE_SECRET` (32 random bytes, base64url). `/invite` exchanges it for
  an HttpOnly, Secure, SameSite=Lax cookie (`v1.<expiry>.<HMAC-SHA256>`, 14 days). Rotate the secret to revoke.
- **Limits on top of the API's own** (per question `QUESTION_BUDGET_SGD`, per user per day, daily ceiling): at most 3
  new solves a day for all invited browsers together (Singapore day, Workers KV `INVITE_KV`; a cached answer or a
  refusal gives the count back), and a new solve only while the user's AI spend today (`GET /api/v1/usage`) leaves
  SGD 0.30 under SGD 1.00. Without the secret or the KV binding nothing opens (503 / 403, fail closed).
- **Label:** the gateway labels every finished solution "Tham khảo — chưa kiểm chứng đầy đủ", never "Đã kiểm chứng",
  even when the API says verified (reason `trust_not_assessed`): no release evaluation covers this code yet.
- **Not enforced by an API that predates b2a32fd/7e43c97:** the SGD 45 monthly ceiling, session-only deletion on
  logout and the retention sweep. Invited solving adds at most 3 solves a day (≤ about SGD 0.90 at the per-question cap).

```bash
# once: KV namespace and secret (owner-authorized; the secret value never goes into a file in the repo)
npx cf kv namespaces create --title math-teacher-invite          # note the id
npx cf workers secrets update …                                  # MT_INVITE_SECRET on Worker math-teacher
# build and deploy from a clean clone (no .env.local)
NEXT_PUBLIC_TURNSTILE_SITE_KEY=<site key> MT_PREVIEW_SOLVING=invite MT_INVITE_KV_ID=<id> npm run build:preview
MT_PREVIEW_SOLVING=invite MT_INVITE_KV_ID=<id> npm run deploy:preview
```
