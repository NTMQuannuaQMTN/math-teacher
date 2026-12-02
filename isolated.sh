#!/usr/bin/env bash
# Run a command in the ISOLATED Math Teacher development copy, refusing any configuration that could reach the
# running app (its checkout, database server, storage) or a live model provider.
#
#   ./isolated.sh check                      # verify the isolation only
#   ./isolated.sh pytest -q                  # run the API tests in isolation
#   ./isolated.sh ruff check app tests       # any command, run from services/api
#
# Isolation boundaries (see docs/math-agent/math-teacher-isolation-and-math-checks-report.md §3 and §10):
#   checkout   this directory (a clone, not a worktree), outside every path the running app's `--reload` watches
#   database   Docker container math-teacher-isolated-pg on 127.0.0.1:54339 (tmpfs; never the app's :54329)
#   storage    services/api/var/storage inside this copy; tests use pytest tmp dirs
#   providers  no API key, SoCLaaS URL a dead loopback port (127.0.0.1:9); tests inject scripted providers and
#              block every non-loopback socket (tests/conftest.py)
#   ports      a dev server here, if ever needed, uses :8100 (the app uses :8000 and :3000)
set -euo pipefail

ISO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
API="$ISO_ROOT/services/api"
APP_CHECKOUT="/Users/qnrj/Code/math-teacher"
ISO_PG="postgresql+asyncpg://isodev:isodev@127.0.0.1:54339/isodev"

refuse() { echo "REFUSED (isolation): $*" >&2; exit 3; }

# 1. Never run inside, or below, the running app's checkout.
case "$ISO_ROOT/" in "$APP_CHECKOUT/"*) refuse "this copy is inside the app checkout ($APP_CHECKOUT)";; esac
case "$(pwd -P)/" in "$APP_CHECKOUT/"*) refuse "current directory is inside the app checkout";; esac
[ "$(git -C "$ISO_ROOT" rev-parse --show-toplevel)" = "$ISO_ROOT" ] || refuse "not the isolated clone's own repository"
[ -z "$(git -C "$ISO_ROOT" remote)" ] || refuse "the isolated clone must have no remotes (nothing can be pushed)"

# 2. No inherited credentials or database/provider settings: everything comes from the isolated .env below.
unset SOCLAAS_API_KEY SOCLAAS_BASE_URL DATABASE_URL TEST_DATABASE_ADMIN_URL STORAGE_LOCAL_DIR STORAGE_BACKEND \
      S3_ENDPOINT_URL S3_ACCESS_KEY_ID S3_SECRET_ACCESS_KEY LLM_PROVIDER OCR_PROVIDER MODEL_CATALOG_JSON || true
ENV_FILE="$API/.env"
[ -f "$ENV_FILE" ] || refuse "missing $ENV_FILE (settings would fall back to the app's database)"
grep -Eq '^SOCLAAS_API_KEY=.+' "$ENV_FILE" && refuse ".env holds a provider key"
grep -Eq '^DATABASE_URL=postgresql\+asyncpg://isodev:isodev@127\.0\.0\.1:54339/isodev$' "$ENV_FILE" \
  || refuse ".env DATABASE_URL is not the isolated database"
grep -Eq ':54329|/mathtutor([?/ ]|$)' "$ENV_FILE" && refuse ".env mentions the app's database"
grep -Eq '^SOCLAAS_BASE_URL=http://127\.0\.0\.1:9/v1$' "$ENV_FILE" || refuse "SoCLaaS URL must be the dead loopback port"
grep -Eq '^SOCLAAS_API_KEY=' "$ENV_FILE" && refuse ".env must not set SOCLAAS_API_KEY at all"
grep -Eq '^STORAGE_LOCAL_DIR=var/storage$' "$ENV_FILE" || refuse "storage must be this copy's var/storage"

# 3. The isolated database container must be the one answering on :54339.
docker inspect -f '{{.State.Running}}' math-teacher-isolated-pg 2>/dev/null | grep -q true \
  || refuse "container math-teacher-isolated-pg is not running (see the report §10)"
docker port math-teacher-isolated-pg 5432/tcp | grep -q '127.0.0.1:54339' || refuse "isolated database not on :54339"

export TEST_DATABASE_ADMIN_URL="$ISO_PG"   # tests create/drop their own database on the isolated server only
export DATABASE_URL="$ISO_PG"
export UV_PROJECT_ENVIRONMENT="$API/.venv"  # this copy's own virtual environment

cd "$API"
# 4. Python-level confirmation of what the app settings and the test fixtures will actually use.
uv run --frozen python -I - <<'PY'
import os, sys
sys.path.insert(0, os.getcwd())
from urllib.parse import urlsplit
from app.config import Settings
s = Settings()
db = urlsplit(s.database_url.replace("+asyncpg", ""))
admin = urlsplit(os.environ["TEST_DATABASE_ADMIN_URL"].replace("+asyncpg", ""))
problems = []
if (db.hostname, db.port, db.path) != ("127.0.0.1", 54339, "/isodev"): problems.append(f"app database {db.port}{db.path}")
if admin.port != 54339: problems.append(f"test admin database port {admin.port}")
if s.soclaas_api_key is not None and s.soclaas_api_key.get_secret_value(): problems.append("provider key present")
base = urlsplit(s.soclaas_base_url)
if (base.hostname, base.port) != ("127.0.0.1", 9): problems.append(f"provider URL {base.hostname}:{base.port}")
storage = os.path.realpath(s.storage_local_dir)
if storage.startswith("/Users/qnrj/Code/math-teacher/"): problems.append("storage inside the app checkout")
if problems:
    print("REFUSED (isolation): " + "; ".join(problems), file=sys.stderr); sys.exit(3)
print(f"isolation ok: db=:{db.port}{db.path} tests=:{admin.port} provider=dead-loopback:9 key=absent "
      f"storage={storage}")
PY

[ "${1:-}" = "check" ] && exit 0
exec uv run --frozen "$@"
