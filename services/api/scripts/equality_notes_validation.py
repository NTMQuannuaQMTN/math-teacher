"""Examiner-ONLY paired validation of the deterministic equality notes: OFF (no equality notes) versus ON (with them),
both with the app's rubric A, in the ISOLATED development copy.

Run only through ../../isolated-live-examiner.sh, as the `equality-notes` subcommand of
scripts/examiner_live_validation.py (the same wrapper, per-process credential injection and guards as before):

    ./isolated-live-examiner.sh equality-notes --lessons L --expect-lessons-sha256 S --plan P \
        --expect-plan-sha256 T --out O

Every judgement goes through the production `critique_solution` with the app's routing, sampling, token limit, retries
and system prompt (CRITIC_SYSTEM; this module never passes `system=`). The modular analysis and the equality analysis
are computed ONCE per lesson (the app's own bounded child-process runs) before any provider call. Arm OFF passes an
empty equality analysis (so no equality note), arm ON passes the computed one; the modular notes are the same in both.
The examiner inputs of both arms are hashed and must equal the hashes frozen in the plan, or nothing is sent. Every
request actually sent is hashed too (system text, user text, and the call parameters), through a pass-through gateway.

Refuses BEFORE any request: lesson set, plan, rubric A or equality-checker source whose hash is not the frozen one;
limits other than CAP_SGD / MAX_REQUESTS; arms other than OFF/ON; examiner inputs that differ from the frozen ones;
anything the isolation preflight rejects. During the run a fresh `ExaminerOnlyGuard` (session cap, every pending
reservation at its full amount, request limit, purpose "critique" only) refuses before reserving; the run then stops
and every remaining judgement is reported as not run. Results are written after every judgement. No credentials and
no hidden reasoning text are recorded (the examiner runs with thinking off; only its JSON findings are kept).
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

from app.agents.critic import CRITIC_SYSTEM, critic_user, critique_solution
from app.config import get_settings
from app.container import build_container
from app.diagnostics.evidence import digest
from app.diagnostics.spend_guard import guarding
from app.providers.gateway import CallContext
from app.solvers.schemas import ModelSolution
from app.verification import acceptance as acceptance_policy
from app.verification import equality_claims, modular_claims

CAP_SGD = Decimal("0.15")
MAX_REQUESTS = 40
ARMS = ("OFF", "ON")
RUBRIC_A_SHA256 = "bf7f17d93afca61bf1f407c26f6b059bd4a4d0135f2579b8764972e78f37a058"  # frozen 2026-11-30
EQUALITY_SOURCE_SHA256 = "5330b3e0652de724f387248b53c96f9bdde5a5f4dc5f6aea49af2df407353bb2"  # frozen 2026-11-30
LESSON_FIELDS = {"key", "problem_text", "solution", "solution_digest"}  # nothing else may reach the examiner
CALL_PARAMETERS = ("tier", "schema_name", "max_tokens", "temperature", "thinking", "timeout_seconds", "max_retries")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def equality_source_sha256() -> str:
    return hashlib.sha256(Path(equality_claims.__file__).read_bytes()).hexdigest()


def check_frozen(lessons_raw: str, expect_lessons: str, plan_raw: str, expect_plan: str) -> list[str]:
    """Every reason to refuse before anything is sent (empty list: the frozen inputs and code are intact)."""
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
    if sha256(CRITIC_SYSTEM) != RUBRIC_A_SHA256 or plan.get("rubric_a_sha256") != RUBRIC_A_SHA256:
        problems.append("rubric A differs from the frozen text")
    if equality_source_sha256() != EQUALITY_SOURCE_SHA256 or plan.get("equality_source_sha256") != \
            EQUALITY_SOURCE_SHA256:
        problems.append("equality checker differs from the frozen code")
    if Decimal(plan.get("cap_sgd", "-1")) != CAP_SGD or plan.get("max_requests") != MAX_REQUESTS:
        problems.append("plan limits differ from the runner's")
    keys = {lesson["key"] for lesson in lessons}
    if {e["lesson"] for e in plan["order"]} != keys or any(e["arm"] not in ARMS for e in plan["order"]):
        problems.append("plan does not match the lesson set or uses another arm")
    if set(plan.get("inputs", {})) != keys:
        problems.append("plan has no frozen examiner inputs for every lesson")
    return problems


def arm_notes(arm: str, claims: modular_claims.Analysis, equalities: equality_claims.Analysis) -> list[str]:
    """The tool notes of one arm: the modular notes always, the equality notes only in ON (appended, never truncating
    the modular ones)."""
    notes = modular_claims.examiner_notes(claims)
    return notes + (equality_claims.examiner_notes(equalities) if arm == "ON" else [])


def arm_equalities(arm: str, equalities: equality_claims.Analysis) -> equality_claims.Analysis:
    """What the arm passes to `critique_solution`: the computed analysis (ON) or an empty, complete one (OFF)."""
    return equalities if arm == "ON" else equality_claims.Analysis()


class RecordingGateway:
    """Pass-through to the real gateway that hashes what each request sends (never the credential)."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.sent: list[dict[str, Any]] = []

    async def structured(self, **kwargs: Any) -> Any:
        messages = kwargs.get("messages", [])
        self.sent.append({"system_sha256": sha256(messages[0].content), "user_sha256": sha256(messages[1].content),
                          "parameters": {k: kwargs.get(k) for k in CALL_PARAMETERS}})
        return await self.inner.structured(**kwargs)


async def precompute(lessons: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Both analyses once per lesson, and the examiner inputs of both arms."""
    analyses: dict[str, Any] = {}
    records: dict[str, Any] = {}
    for key, lesson in lessons.items():
        solution = ModelSolution.model_validate(lesson["solution"])
        assert digest(solution) == lesson["solution_digest"], key
        claims = await modular_claims.analyse_bounded(solution)
        equalities = await equality_claims.analyse_bounded(lesson["problem_text"], solution)
        inputs = {arm: sha256(critic_user(lesson["problem_text"], solution, arm_notes(arm, claims, equalities)))
                  for arm in ARMS}
        analyses[key] = (solution, claims, equalities)
        records[key] = {
            "reviewed_solution_digest": lesson["solution_digest"], "modular_status": claims.status,
            "modular_notes": modular_claims.examiner_notes(claims),
            "deterministic_defects": modular_claims.defects(claims),
            "equality_status": equalities.status, "equality_seconds": equalities.seconds,
            "equality_notes": equality_claims.examiner_notes(equalities), "equality_record": equalities.record(),
            "user_sha256": inputs, "system_sha256": sha256(CRITIC_SYSTEM),
            "arms_identical": inputs["OFF"] == inputs["ON"]}
    return analyses, records


async def run(lessons_raw: str, expect_lessons: str, plan_raw: str, expect_plan: str, out_path: Path,
              dry_run: bool) -> int:
    from scripts.examiner_live_validation import ExaminerOnlyGuard, ledger, preflight

    problems = check_frozen(lessons_raw, expect_lessons, plan_raw, expect_plan)
    settings = get_settings()
    if not dry_run and not problems:
        problems += preflight(settings)
    if problems:
        print("REFUSED: " + "; ".join(problems), file=sys.stderr)
        return 3
    lessons = {lesson["key"]: lesson for lesson in json.loads(lessons_raw)["lessons"]}
    plan = json.loads(plan_raw)
    analyses, records = await precompute(lessons)
    changed = [k for k in lessons if records[k]["user_sha256"] != plan["inputs"][k]]
    if changed:
        print(f"REFUSED: examiner inputs differ from the frozen ones for {changed}", file=sys.stderr)
        return 3
    report: dict[str, Any] = {"session": plan["session"], "lessons_sha256": expect_lessons, "plan_sha256": expect_plan,
                              "rubric_a_sha256": RUBRIC_A_SHA256, "equality_source_sha256": EQUALITY_SOURCE_SHA256,
                              "cap_sgd": str(CAP_SGD), "max_requests": MAX_REQUESTS, "dry_run": dry_run,
                              "analyses": records, "judgements": []}

    def save() -> None:
        tmp = out_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(out_path)

    container = build_container(settings)
    try:
        status = await container.budget.status()
        guard = ExaminerOnlyGuard(CAP_SGD, status.reserved_sgd, MAX_REQUESTS)  # new session: only open reservations
        report["ledger_before"] = await ledger(container)
        report["budget_before"] = {"spent_sgd": str(status.spent_sgd), "reserved_sgd": str(status.reserved_sgd)}
        report["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        gateway = RecordingGateway(container.gateway)
        stopped = False
        with guarding(guard):
            for entry in plan["order"]:
                key, arm = entry["lesson"], entry["arm"]
                lesson = lessons[key]
                solution, claims, equalities = analyses[key]
                row: dict[str, Any] = {**entry, "reviewed_solution_digest": lesson["solution_digest"],
                                       "user_sha256": records[key]["user_sha256"][arm]}
                if stopped:
                    row["examiner"] = "not_run (session limit reached earlier)"
                    report["judgements"].append(row)
                    continue
                requests0, charged0, refused0, sent0 = guard.requests, guard.charged, len(guard.refused), \
                    len(gateway.sent)
                started = time.monotonic()
                result = None
                if not dry_run:
                    result = await critique_solution(gateway, CallContext("critique", None, None),  # type: ignore[arg-type]
                                                     lesson["problem_text"], solution, claims=claims,
                                                     equalities=arm_equalities(arm, equalities))
                row["seconds"] = round(time.monotonic() - started, 1)
                row["requests"] = guard.requests - requests0
                row["charged_sgd"] = str(guard.charged - charged0)
                row["sent"] = gateway.sent[sent0:]
                defects = records[key]["deterministic_defects"]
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
                print(f"{entry['seq']:>2} {key} {arm}{entry['rep']}: {verdict} requests={row['requests']} "
                      f"charged={row['charged_sgd']} {row['seconds']}s", flush=True)
        report["guard"] = guard.snapshot()
        report["ledger_after"] = await ledger(container)
        report["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    finally:
        await container.aclose()
        await asyncio.to_thread(save)
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="equality-notes", description=__doc__.splitlines()[0])
    parser.add_argument("--lessons", type=Path, required=True)
    parser.add_argument("--expect-lessons-sha256", required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--expect-plan-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true", help="everything except the provider calls")
    args = parser.parse_args(argv)
    return asyncio.run(run(args.lessons.read_text(encoding="utf-8"), args.expect_lessons_sha256,
                           args.plan.read_text(encoding="utf-8"), args.expect_plan_sha256, args.out, args.dry_run))
