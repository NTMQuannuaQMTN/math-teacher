"""Examiner-ONLY paired calibration of rubric A (the app's CRITIC_SYSTEM) against an experimental candidate B
(app/agents/critic_candidates.py), in the ISOLATED development copy.

Run only through ../../isolated-live-examiner.sh, as the `calibrate` subcommand of scripts/examiner_live_validation.py
(the same wrapper, credential injection and guards as the earlier examiner-only validation):

    ./isolated-live-examiner.sh calibrate --lessons L --expect-lessons-sha256 S --plan P --expect-plan-sha256 T --out O

Nothing else is generated (no solver, OCR, formalizer, editor, hints or tutoring call). Every judgement goes through the
production `critique_solution` with the app's routing, sampling, token limit and retries; the ONLY difference between
the arms is the `system` text. Tool notes are computed once per lesson (`modular_claims.analyse_bounded`, the app's
own bounded analysis) before any provider call, and the same analysis is passed to all four judgements of that lesson.
The examiner sees only the problem, the numbered solution and those notes: expected findings and reference answers
live in files this module never opens.

Refuses BEFORE any request: a lesson set, plan or rubric whose hash is not the frozen one; a plan whose limits differ
from CAP_SGD / MAX_REQUESTS; anything the isolation preflight rejects. During the run a fresh `ExaminerOnlyGuard`
(session cap, every pending reservation at its full amount, request limit, purpose "critique" only) refuses before
reserving. Judgements run sequentially in the frozen counterbalanced order; when the guard refuses, the run stops and
every remaining judgement is reported as not run. Results are written after every judgement. No credentials and no
hidden reasoning text are recorded (the examiner runs with thinking off; only its JSON findings are kept).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.agents.critic import critic_user, critique_solution
from app.agents.critic_candidates import RUBRICS, rubric_sha256
from app.config import get_settings
from app.container import build_container
from app.diagnostics.evidence import digest
from app.diagnostics.spend_guard import guarding
from app.providers.gateway import CallContext
from app.solvers.schemas import ModelSolution
from app.verification import acceptance as acceptance_policy
from app.verification import modular_claims

CAP_SGD = Decimal("0.25")
MAX_REQUESTS = 40
LESSON_FIELDS = {"key", "problem_text", "solution", "solution_digest"}  # nothing else may reach the examiner


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_frozen(lessons_raw: str, expect_lessons: str, plan_raw: str, expect_plan: str) -> list[str]:
    """Every reason to refuse before anything is sent (empty list: the frozen inputs are intact)."""
    problems = []
    if sha256(lessons_raw) != expect_lessons:
        problems.append("lesson set hash is not the frozen one")
    if sha256(plan_raw) != expect_plan:
        problems.append("plan hash is not the frozen one")
    if problems:
        return problems
    lessons = json.loads(lessons_raw)["lessons"]
    plan = json.loads(plan_raw)
    for lesson in lessons:
        if set(lesson) != LESSON_FIELDS:
            problems.append(f"{lesson.get('key')}: unexpected fields {sorted(set(lesson) - LESSON_FIELDS)}")
    if plan.get("lessons_sha256") != expect_lessons:
        problems.append("plan was frozen for another lesson set")
    for name in ("A", "B"):
        if plan.get("rubric_sha256", {}).get(name) != rubric_sha256(name):
            problems.append(f"rubric {name} differs from the frozen text")
    if Decimal(plan.get("cap_sgd", "-1")) != CAP_SGD or plan.get("max_requests") != MAX_REQUESTS:
        problems.append("plan limits differ from the runner's")
    keys = {lesson["key"] for lesson in lessons}
    if {e["lesson"] for e in plan["order"]} != keys or any(e["rubric"] not in RUBRICS for e in plan["order"]):
        problems.append("plan does not match the lesson set")
    return problems


def examiner_request(rubric: str, problem: str, solution: ModelSolution, notes: list[str]) -> dict[str, str]:
    """The two messages a judgement sends (for hashing / offline comparison; the call itself builds the same)."""
    return {"system": RUBRICS[rubric], "user": critic_user(problem, solution, notes)}


async def run(lessons_raw: str, expect_lessons: str, plan_raw: str, expect_plan: str, out_path: Path,
              dry_run: bool) -> int:
    from scripts.examiner_live_validation import ExaminerOnlyGuard, ledger, preflight

    problems = check_frozen(lessons_raw, expect_lessons, plan_raw, expect_plan)
    settings = get_settings()
    if not dry_run:
        problems += preflight(settings)
    if problems:
        print("REFUSED: " + "; ".join(problems), file=sys.stderr)
        return 3
    lessons = {lesson["key"]: lesson for lesson in json.loads(lessons_raw)["lessons"]}
    plan = json.loads(plan_raw)
    report: dict[str, Any] = {"session": plan["session"], "lessons_sha256": expect_lessons, "plan_sha256": expect_plan,
                              "rubric_sha256": plan["rubric_sha256"], "cap_sgd": str(CAP_SGD),
                              "max_requests": MAX_REQUESTS, "dry_run": dry_run, "analyses": {}, "judgements": []}

    def save() -> None:
        tmp = out_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(out_path)

    # Tool notes: once per lesson, before any provider call, shared by all of that lesson's judgements.
    solutions: dict[str, ModelSolution] = {}
    claims: dict[str, modular_claims.Analysis] = {}
    for key, lesson in lessons.items():
        solution = ModelSolution.model_validate(lesson["solution"])
        assert digest(solution) == lesson["solution_digest"], key
        analysis = await modular_claims.analyse_bounded(solution)
        notes = modular_claims.examiner_notes(analysis)
        solutions[key], claims[key] = solution, analysis
        report["analyses"][key] = {
            "reviewed_solution_digest": lesson["solution_digest"], "status": analysis.status,
            "seconds": analysis.seconds, "checks": len(analysis.checks), "tool_notes_sent": notes,
            "deterministic_defects": modular_claims.defects(analysis),
            "examiner_input_sha256": {r: {k: sha256(v) for k, v in examiner_request(
                r, lesson["problem_text"], solution, notes).items()} for r in ("A", "B")}}

    container = build_container(settings)
    try:
        status = await container.budget.status()
        guard = ExaminerOnlyGuard(CAP_SGD, status.reserved_sgd, MAX_REQUESTS)  # new session: only open reservations
        report["ledger_before"] = await ledger(container)
        report["budget_before"] = {"spent_sgd": str(status.spent_sgd), "reserved_sgd": str(status.reserved_sgd)}
        report["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        stopped = False
        with guarding(guard):
            for entry in plan["order"]:
                key, rubric = entry["lesson"], entry["rubric"]
                lesson, solution = lessons[key], solutions[key]
                row: dict[str, Any] = {**entry, "reviewed_solution_digest": lesson["solution_digest"]}
                if stopped:
                    row["examiner"] = "not_run (session limit reached earlier)"
                    report["judgements"].append(row)
                    continue
                requests0, charged0, refused0 = guard.requests, guard.charged, len(guard.refused)
                started = time.monotonic()
                result = None
                if not dry_run:
                    assert container.gateway is not None
                    result = await critique_solution(container.gateway, CallContext("critique", None, None),
                                                     lesson["problem_text"], solution, claims=claims[key],
                                                     system=RUBRICS[rubric])
                row["seconds"] = round(time.monotonic() - started, 1)
                row["requests"] = guard.requests - requests0
                row["charged_sgd"] = str(guard.charged - charged0)
                defects = report["analyses"][key]["deterministic_defects"]
                if result is None:
                    row["examiner"] = "not_called (dry run)" if dry_run else "unavailable"
                    if len(guard.refused) > refused0:
                        row["examiner"] = "refused by the session guard"
                        stopped = True
                    blocking = bool(defects)
                else:
                    row["examiner"] = result.critique.model_dump(mode="json")
                    blocking = bool(acceptance_policy.blocking_findings(result.critique, defects, []))
                row["acceptance_consequence"] = "withheld (blocking findings)" if blocking else \
                    "not blocked by examiner or deterministic checks"
                report["judgements"].append(row)
                await asyncio.to_thread(save)
                verdict = row["examiner"] if isinstance(row["examiner"], str) else row["examiner"]["verdict"]
                print(f"{entry['seq']:>2} {key} {rubric}{entry['rep']}: {verdict} requests={row['requests']} "
                      f"charged={row['charged_sgd']} {row['seconds']}s", flush=True)
        report["guard"] = guard.snapshot()
        report["ledger_after"] = await ledger(container)
        report["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    finally:
        await container.aclose()
        await asyncio.to_thread(save)
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="calibrate", description=__doc__.splitlines()[0])
    parser.add_argument("--lessons", type=Path, required=True)
    parser.add_argument("--expect-lessons-sha256", required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--expect-plan-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true", help="everything except the provider calls")
    args = parser.parse_args(argv)
    return asyncio.run(run(args.lessons.read_text(encoding="utf-8"), args.expect_lessons_sha256,
                           args.plan.read_text(encoding="utf-8"), args.expect_plan_sha256, args.out, args.dry_run))
