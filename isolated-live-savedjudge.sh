#!/usr/bin/env bash
# Judging-only saved-output OFF/ON (examiner calls only, no generation) from the ISOLATED copy, 2026-12-01:
# services/api/scripts/savedjudge_evaluation.py. Same credential handling as ./isolated-live-examiner.sh.
#
#   ./isolated-live-savedjudge.sh judge --frozen F --lessons L --manifest M --session S --out O
#
# What differs from ./isolated.sh, and only for this ONE process:
#   - the existing authorised SoCLaaS key is read from the running app's .env (READ-ONLY: never copied, printed,
#     passed as an argument or written anywhere) and the live SoCLaaS URL from the same file;
#   - the isolated ledger's daily ceiling is SGD 1.60 (restricted mode from 1.55), as for the 2026-12-01 fresh run:
#     the task's own SGD 1.00 cap (BoundedCapGuard) binds first; today's isolated ledger day (Asia/Singapore) had
#     SGD 0.462645 spent on 2026-12-01; this task's cap is 0.40, so even on that day 0.47 + 0.40 stays below 1.52.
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
SOCLAAS_API_KEY="$KEY" SOCLAAS_BASE_URL="$URL" exec uv run --frozen python -I scripts/savedjudge_evaluation.py "$@"
