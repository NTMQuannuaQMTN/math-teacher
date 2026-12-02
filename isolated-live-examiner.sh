#!/usr/bin/env bash
# Examiner-ONLY live validation from the ISOLATED copy (services/api/scripts/examiner_live_validation.py).
#
#   ./isolated-live-examiner.sh --lessons ../../iso-records/examiner-validation/lessons.json \
#       --expect-sha256 <frozen sha> --out ../../iso-records/examiner-validation/results.json
#
# What differs from ./isolated.sh, and only for this ONE process:
#   - the existing authorised SoCLaaS key is read from the running app's .env (READ-ONLY: never copied, printed,
#     passed as an argument or written anywhere) and the live SoCLaaS URL from the same file;
#   - the daily ceiling of the (empty, isolated) ledger is set to SGD 0.50, below the runner's own 0.50 allowance;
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
export DAILY_BUDGET_SGD=0.50 RESTRICTED_BUDGET_SGD=0.48 WARNING_BUDGET_SGD=0.45 PER_USER_DAILY_BUDGET_SGD=0.50
SOCLAAS_API_KEY="$KEY" SOCLAAS_BASE_URL="$URL" exec uv run --frozen python -I scripts/examiner_live_validation.py "$@"
