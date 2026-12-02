#!/usr/bin/env bash
# Fresh real-output evaluation (generation + paired examiner) from the ISOLATED copy, 2026-12-01:
# services/api/scripts/fresh_algebra_evaluation.py. Same credential handling as ./isolated-live-examiner.sh.
#
#   ./isolated-live-fresh.sh generate --manifest M --expect-sha256 S --session X --out D
#   ./isolated-live-fresh.sh judge --lessons L --expect-lessons-sha256 S --plan P --expect-plan-sha256 T --session X --out O
#
# What differs from ./isolated.sh, and only for this ONE process:
#   - the existing authorised SoCLaaS key is read from the running app's .env (READ-ONLY: never copied, printed,
#     passed as an argument or written anywhere) and the live SoCLaaS URL from the same file;
#   - the isolated ledger's daily ceiling is SGD 1.60 (restricted mode from 1.55): just above the session's own
#     SGD 1.50 allowance, which binds first, and high enough that restricted mode can never switch the solver to the
#     fast model during the session (today's isolated ledger day, Asia/Singapore, had no spend at the start).
# Everything else is the offline guard: same location, database, storage and .env checks (./isolated.sh check),
# the isolated .env itself still has no key and the dead provider URL, and the tests' network guard is untouched.
set -euo pipefail

ISO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
APP_ENV="/Users/qnrj/Code/math-teacher/services/api/.env"
ISO_PG="postgresql+asyncpg://isodev:isodev@127.0.0.1:54339/isodev"

"$ISO_ROOT/isolated.sh" check >&2  # refuses (exit 3) on any isolation problem

[ -r "$APP_ENV" ] || { echo "REFUSED: no readable credential source" >&2; exit 3; }
KEY="$(sed -n 's/^SOCLAAS_API_KEY=//p' "$APP_ENV" | tail -1)"
URL="$(sed -n 's/^SOCLAAS_BASE_URL=//p' "$APP_ENV" | tail -1)"
[ -n "$KEY" ] || { echo "REFUSED: no SoCLaaS key available" >&2; exit 3; }
case "$URL" in https://*) ;; *) echo "REFUSED: live provider URL is not https" >&2; exit 3;; esac

cd "$ISO_ROOT/services/api"
unset TEST_DATABASE_ADMIN_URL
export DATABASE_URL="$ISO_PG" STORAGE_LOCAL_DIR=var/storage UV_PROJECT_ENVIRONMENT="$PWD/.venv"
export DAILY_BUDGET_SGD=1.60 RESTRICTED_BUDGET_SGD=1.55 WARNING_BUDGET_SGD=1.52 PER_USER_DAILY_BUDGET_SGD=1.60
SOCLAAS_API_KEY="$KEY" SOCLAAS_BASE_URL="$URL" exec uv run --frozen python -I scripts/fresh_algebra_evaluation.py "$@"
