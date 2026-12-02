"""Examiner-ONLY live validation on a frozen set of saved lessons, in the ISOLATED development copy.

Run only through ../../isolated-live-examiner.sh, which injects the provider key into this one process (never written
to disk). Nothing else is generated: no solver, formalizer, editor, hints or tutoring call. Each lesson goes through
the production examiner path unchanged — `critique_solution` with the app's model routing, sampling and output
settings, and the tool notes the app computes for that exact text (`modular_claims.analyse_bounded`). The examiner sees
only the problem, the numbered solution and those notes: never evaluation labels, official answers or expected
findings (expected.json is not opened here).

Guards (all refuse BEFORE a request is reserved or sent):
- isolation: the app settings must point at the isolated database (:54339/isodev) and this copy's storage;
- a SpendGuard (app/diagnostics/spend_guard.py) capped at CAP_SGD, counting earlier ledger spend and every pending
  reservation at its full reserved amount;
- at most MAX_REQUESTS provider requests in total, transport retries and JSON repairs included;
- only purpose "critique" may reach the provider; lessons run sequentially.
The output records findings, digests, timings and ledger amounts; no credentials and no hidden reasoning text.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
import time
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from app.agents.critic import critic_user, critique_solution
from app.config import get_settings
from app.container import build_container
from app.diagnostics.evidence import digest
from app.diagnostics.spend_guard import SessionAllowanceExceeded, SpendGuard, guarding
from app.providers.gateway import CallContext
from app.solvers.schemas import ModelSolution
from app.verification import acceptance as acceptance_policy
from app.verification import modular_claims

CAP_SGD = Decimal("0.50")
MAX_REQUESTS = 12
APP_CHECKOUT = "/Users/qnrj/Code/math-teacher"


class ExaminerOnlyGuard(SpendGuard):
    """The session allowance plus a hard request count and a purpose filter."""

    def __init__(self, cap_sgd: Decimal, prior_sgd: Decimal, max_requests: int) -> None:
        super().__init__(cap_sgd, prior_sgd)
        self.max_requests = max_requests

    def before_reserve(self, amount: Decimal, *, purpose: str, model: str) -> None:
        if purpose != "critique" or self.requests >= self.max_requests:
            why = "purpose not allowed" if purpose != "critique" else "request limit reached"
            self.refused.append({"purpose": purpose, "model": model, "reservation_sgd": str(amount), "why": why})
            raise SessionAllowanceExceeded(details={"purpose": purpose, "why": why})
        super().before_reserve(amount, purpose=purpose, model=model)


def preflight(settings: Any) -> list[str]:
    problems = []
    db = urlsplit(settings.database_url.replace("+asyncpg", ""))
    if (db.hostname, db.port, db.path) != ("127.0.0.1", 54339, "/isodev"):
        problems.append("database is not the isolated one")
    if os.path.realpath(settings.storage_local_dir).startswith(APP_CHECKOUT + "/"):
        problems.append("storage inside the app checkout")
    if os.path.realpath(__file__).startswith(APP_CHECKOUT + "/"):
        problems.append("runner is inside the app checkout")
    if settings.llm_provider != "soclaas" or settings.soclaas_api_key is None \
            or not settings.soclaas_api_key.get_secret_value():
        problems.append("no injected SoCLaaS key")
    base = urlsplit(settings.soclaas_base_url)
    if base.scheme != "https" or base.hostname in ("127.0.0.1", "localhost"):
        problems.append("provider URL is not the live SoCLaaS https endpoint")
    return problems


async def ledger(container: Any) -> dict[str, Any]:
    async with container.db.sessionmaker() as session:
        rows = (await session.execute(text(
            "select status, purpose, count(*), coalesce(sum(reserved_sgd), 0), coalesce(sum(actual_sgd), 0) "
            "from llm_calls group by status, purpose order by status, purpose"))).all()
    return {"rows": [{"status": r[0], "purpose": r[1], "count": r[2], "reserved_sgd": str(r[3]),
                      "actual_sgd": str(r[4])} for r in rows]}


async def run(raw: str, expect_sha: str, out_path: Path, dry_run: bool) -> int:
    sha = hashlib.sha256(raw.encode()).hexdigest()
    if sha != expect_sha:
        print(f"REFUSED: lesson set hash {sha[:16]} is not the frozen one", file=sys.stderr)
        return 3
    frozen = json.loads(raw)
    settings = get_settings()
    problems = [] if dry_run else preflight(settings)
    if problems:
        print("REFUSED (isolation/guard): " + "; ".join(problems), file=sys.stderr)
        return 3
    container = build_container(settings)
    report: dict[str, Any] = {"lesson_set_sha256": sha, "cap_sgd": str(CAP_SGD), "max_requests": MAX_REQUESTS,
                              "dry_run": dry_run, "lessons": []}
    try:
        status = await container.budget.status()
        prior = status.spent_sgd + status.reserved_sgd
        guard = ExaminerOnlyGuard(CAP_SGD, prior, MAX_REQUESTS)
        report["ledger_before"] = await ledger(container)
        report["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        with guarding(guard):
            for lesson in frozen["lessons"]:
                solution = ModelSolution.model_validate(lesson["solution"])
                assert digest(solution) == lesson["solution_digest"], lesson["key"]
                claims = await modular_claims.analyse_bounded(solution)
                notes = modular_claims.examiner_notes(claims)
                defects = modular_claims.defects(claims)
                prompt = critic_user(lesson["problem_text"], solution, notes)
                entry: dict[str, Any] = {
                    "key": lesson["key"], "reviewed_solution_digest": digest(solution),
                    "examiner_input_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                    "tool_analysis": {"status": claims.status, "seconds": claims.seconds,
                                      "checks": len(claims.checks)},
                    "tool_notes_sent": notes, "deterministic_defects": defects}
                requests0, charged0 = guard.requests, guard.charged
                started = time.monotonic()
                result = None
                if not dry_run:
                    assert container.gateway is not None
                    result = await critique_solution(container.gateway, CallContext("critique", None, None),
                                                     lesson["problem_text"], solution, claims=claims)
                entry["seconds"] = round(time.monotonic() - started, 1)
                entry["requests"] = guard.requests - requests0
                entry["charged_sgd"] = str(guard.charged - charged0)
                if result is None:
                    entry["examiner"] = "unavailable" if not dry_run else "not_called"
                    blocking = bool(defects)
                else:
                    critique = result.critique
                    entry["examiner"] = critique.model_dump(mode="json")
                    blocking = bool(acceptance_policy.blocking_findings(critique, defects, []))
                entry["acceptance_consequence"] = "withheld (blocking findings)" if blocking else \
                    "not blocked by examiner or deterministic checks (other gates as in the stored run)"
                report["lessons"].append(entry)
                verdict = entry["examiner"] if isinstance(entry["examiner"], str) else entry["examiner"]["verdict"]
                print(f"{lesson['key']}: {verdict} requests={entry['requests']} charged={entry['charged_sgd']} "
                      f"{entry['seconds']}s", flush=True)
        report["guard"] = guard.snapshot()
        report["ledger_after"] = await ledger(container)
        report["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    finally:
        await container.aclose()
        await asyncio.to_thread(out_path.write_text, json.dumps(report, ensure_ascii=False, indent=1, default=str),
                                encoding="utf-8")
    return 0


def main() -> int:
    if sys.argv[1:2] == ["calibrate"]:  # paired rubric calibration (scripts/examiner_calibration.py), same wrapper
        from scripts.examiner_calibration import main as calibrate
        return calibrate(sys.argv[2:])
    if sys.argv[1:2] == ["equality-notes"]:  # equality notes OFF vs ON (scripts/equality_notes_validation.py)
        from scripts.equality_notes_validation import main as equality_notes
        return equality_notes(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lessons", type=Path, required=True)
    parser.add_argument("--expect-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true", help="everything except the provider call")
    args = parser.parse_args()
    return asyncio.run(run(args.lessons.read_text(encoding="utf-8"), args.expect_sha256, args.out, args.dry_run))


if __name__ == "__main__":
    raise SystemExit(main())
