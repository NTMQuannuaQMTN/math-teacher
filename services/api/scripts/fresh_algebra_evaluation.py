"""Fresh real-output evaluation of the equality notes, in the ISOLATED development copy (2026-12-01).

Two live phases share ONE guarded session (session.json; the allowance is recomputed from the ledger in every process,
so it persists across phases and processes and is never reset):

  generate  one FIRST-ATTEMPT production solve per frozen problem: the app's Orchestrator with the app's settings,
            confirmed topic (no classify call), formalize (+ its bounded parser repair), ONE solve call (+ the
            gateway's bounded JSON repair and transport retries), deterministic verification and curriculum. No
            examiner, no revision, no editor; hints are refused by the purpose allowlist. A failed or malformed
            generation counts and is never rerun.
  judge     the paired examiner validation: production `critique_solution` with rubric A, arm OFF without equality
            notes and arm ON with them (modular notes in both), one judgement per arm per usable lesson.

Run only through ../../isolated-live-fresh.sh (per-process injection of the existing authorised key; never written
anywhere). `init-session`, `--dry-run` and every check here need no provider.

Session limits (frozen; the runner refuses a session file with any other): SGD 1.50 in total, at most 8 generation
runs, 16 examiner judgements and 48 provider requests (retries and repairs included); the generation phase may use at
most 30 of the 48 requests, so the judgements keep at least 18. Spend = every ledger row of the session's job ids at
its charge, or at its full reservation while open. Requests = those rows. A run or judgement is registered in the
session file BEFORE its first request, so a crash still counts. Sequential only.

Never sent to a model: reference answers, labels, expected findings, equality notes during generation (this runner
never reads references or labels). Every request is hashed through a pass-through gateway; the runner refuses to
forward an examiner request whose system or user text is not the frozen one, and refuses a generation request whose
first user message is not exactly the production prompt built from the problem text alone.
No credentials, prompts or hidden reasoning are written (evidence capture keeps returned content only, think blocks
removed, secrets redacted).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.critic import CRITIC_SYSTEM, critic_user, critique_solution
from app.diagnostics.evidence import digest
from app.diagnostics.spend_guard import SessionAllowanceExceeded, SpendGuard
from app.solvers.schemas import ModelSolution
from app.verification import equality_claims, modular_claims

CAP_SGD = Decimal("1.50")
MAX_GENERATION_RUNS = 8
MAX_JUDGMENTS = 16
MAX_REQUESTS = 48
GENERATION_PHASE_MAX_REQUESTS = 30
LIMITS: dict[str, Any] = {"cap_sgd": str(CAP_SGD), "max_generation_runs": MAX_GENERATION_RUNS,
                          "max_judgments": MAX_JUDGMENTS, "max_requests": MAX_REQUESTS,
                          "generation_phase_max_requests": GENERATION_PHASE_MAX_REQUESTS}
GENERATION_PURPOSES = frozenset({"formalize", "solve"})
JUDGE_PURPOSES = frozenset({"critique"})
ARMS = ("OFF", "ON")
RUBRIC_A_SHA256 = "bf7f17d93afca61bf1f407c26f6b059bd4a4d0135f2579b8764972e78f37a058"
EQUALITY_SOURCE_SHA256 = "0b223e75e04fbd1ce4f3b3b91f113a0bbc0754811233bd09d9a3bdcfad77cbe4"  # frozen 2026-12-01
PROBLEM_FIELDS = {"key", "id", "problem_text", "topic", "input_sha256"}  # nothing else reaches the solver
LESSON_FIELDS = {"key", "problem_text", "solution", "solution_digest"}  # nothing else reaches the examiner
CALL_PARAMETERS = ("tier", "schema_name", "max_tokens", "temperature", "thinking", "timeout_seconds", "max_retries")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def equality_source_sha256() -> str:
    return hashlib.sha256(Path(equality_claims.__file__).read_bytes()).hexdigest()


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# --- the session ------------------------------------------------------------------------------------------------------

def new_session() -> dict[str, Any]:
    return {"session_id": str(uuid.uuid4()), "created_at": now(), **LIMITS, "generation_runs": [], "judgments": []}


def read_session(path: Path) -> dict[str, Any]:
    session: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if {k: session.get(k) for k in LIMITS} != LIMITS:
        raise SystemExit("REFUSED: the session file's limits are not the frozen ones")
    return session


def write_session(path: Path, session: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(session, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def session_job_ids(session: dict[str, Any]) -> list[uuid.UUID]:
    return [uuid.UUID(r["job_id"]) for r in session["generation_runs"] + session["judgments"]]


async def session_usage(container: Any, session: dict[str, Any]) -> dict[str, Any]:
    """From the LEDGER (never from memory): the session's spend (charges; open reservations at their full amount)
    and its provider requests (one ledger row per request, retries and repairs included)."""
    from sqlalchemy import func, select

    from app.models import LlmCall

    ids = session_job_ids(session)
    if not ids:
        return {"spent_or_reserved_sgd": Decimal(0), "requests": 0, "open_reservations": 0}
    async with container.db.sessionmaker() as db:
        total, rows, open_count = (await db.execute(select(
            func.coalesce(func.sum(func.coalesce(LlmCall.actual_sgd, LlmCall.reserved_sgd)), 0), func.count(),
            func.count().filter(LlmCall.status == "reserved")).where(LlmCall.job_id.in_(ids)))).one()
    return {"spent_or_reserved_sgd": Decimal(total), "requests": int(rows), "open_reservations": int(open_count)}


async def ledger_rows(container: Any, job_id: uuid.UUID) -> list[dict[str, Any]]:
    from sqlalchemy import select

    from app.models import LlmCall

    async with container.db.sessionmaker() as db:
        rows = (await db.scalars(select(LlmCall).where(LlmCall.job_id == job_id).order_by(LlmCall.created_at))).all()
    return [{"purpose": r.purpose, "model": r.model, "status": r.status, "outcome": r.outcome,
             "reserved_sgd": str(r.reserved_sgd), "charged_sgd": None if r.actual_sgd is None else str(r.actual_sgd),
             "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens, "latency_ms": r.latency_ms,
             "created_at": r.created_at.isoformat(), "settled_at": r.settled_at.isoformat() if r.settled_at else None}
            for r in rows]


class SessionGuard(SpendGuard):
    """The session allowance (earlier spend of the session from the ledger + this process + every pending
    reservation), a request limit counted the same way, and a purpose allowlist. Refuses before reserving."""

    def __init__(self, cap_sgd: Decimal, prior_sgd: Decimal, prior_requests: int, max_requests: int,
                 purposes: frozenset[str]) -> None:
        super().__init__(cap_sgd, prior_sgd)
        self.prior_requests = prior_requests
        self.max_requests = max_requests
        self.purposes = purposes
        self.sent_purposes: list[str] = []

    def before_reserve(self, amount: Decimal, *, purpose: str, model: str) -> None:
        why = "purpose not allowed" if purpose not in self.purposes else \
            "request limit reached" if self.prior_requests + self.requests >= self.max_requests else None
        if why:
            self.refused.append({"purpose": purpose, "model": model, "reservation_sgd": str(amount), "why": why})
            raise SessionAllowanceExceeded(details={"purpose": purpose, "why": why})
        super().before_reserve(amount, purpose=purpose, model=model)
        self.sent_purposes.append(purpose)

    def snapshot(self) -> dict[str, Any]:
        return {**super().snapshot(), "prior_requests": self.prior_requests, "max_requests": self.max_requests,
                "purposes_allowed": sorted(self.purposes), "sent_purposes": self.sent_purposes}


class RecordingGateway:
    """Pass-through to the real gateway: hashes what each request sends (never the credential) and records the call
    parameters. Examiner phase: (system, last user) must be `expected`. Generation phase: the first user message must
    be one of `problem_prompts` (the production prompts built from the problem text alone)."""

    def __init__(self, inner: Any, problem_prompts: set[str] | None = None) -> None:
        self.inner = inner
        self.problem_prompts = problem_prompts
        self.expected: tuple[str, str] | None = None  # (system sha, user sha) the next requests must have
        self.sent: list[dict[str, Any]] = []

    def __getattr__(self, name: str) -> Any:  # catalog, settings, … of the real gateway
        return getattr(self.inner, name)

    async def structured(self, **kwargs: Any) -> Any:
        messages = kwargs.get("messages", [])
        texts = [m.content if isinstance(m.content, str) else json.dumps(m.content, default=str) for m in messages]
        system = texts[0] if messages and messages[0].role == "system" else ""
        user = texts[-1] if texts else ""
        record = {"purpose": kwargs["ctx"].purpose, "system_sha256": sha256(system), "last_user_sha256": sha256(user),
                  "messages": len(messages), "chars": sum(len(t) for t in texts),
                  "parameters": {k: kwargs.get(k) for k in CALL_PARAMETERS}}
        self.sent.append(record)
        if self.expected is not None and (record["system_sha256"], record["last_user_sha256"]) != self.expected:
            record["refused"] = "request text is not the frozen examiner input"
            raise RuntimeError("examiner request text differs from the frozen input; not sent")
        if self.problem_prompts is not None and record["purpose"] in GENERATION_PURPOSES:
            # (any other purpose goes on to the session guard, which refuses it before reserving)
            first_user = next((t for m, t in zip(messages, texts, strict=True) if m.role == "user"), None)
            record["first_user_is_problem_prompt"] = first_user in self.problem_prompts
            if not record["first_user_is_problem_prompt"]:
                record["refused"] = "first user message is not the production prompt of the problem"
                raise RuntimeError("generation request carries more than the problem; not sent")
        return await self.inner.structured(**kwargs)


def preflight_or_refuse(settings: Any) -> None:
    from scripts.examiner_live_validation import preflight

    problems = preflight(settings)
    if sha256(CRITIC_SYSTEM) != RUBRIC_A_SHA256:
        problems.append("rubric A differs from the frozen text")
    if equality_source_sha256() != EQUALITY_SOURCE_SHA256:
        problems.append("equality checker differs from the frozen code")
    if problems:
        raise SystemExit("REFUSED: " + "; ".join(problems))


# --- phase 1: generation ----------------------------------------------------------------------------------------------

def check_manifest(raw: str, expect: str) -> list[dict[str, Any]]:
    if sha256(raw) != expect:
        raise SystemExit("REFUSED: problem manifest hash is not the frozen one")
    manifest = json.loads(raw)
    problems = manifest["problems"]
    if len(problems) > MAX_GENERATION_RUNS:
        raise SystemExit("REFUSED: more problems than generation runs")
    for p in problems:
        if set(p) != PROBLEM_FIELDS or sha256(p["problem_text"]) != p["input_sha256"]:
            raise SystemExit(f"REFUSED: problem {p.get('key')} has unexpected fields or a changed text")
    if manifest.get("equality_source_sha256") != EQUALITY_SOURCE_SHA256:
        raise SystemExit("REFUSED: the manifest was frozen with another checker")
    return list(problems)


def returned_rounds(evidence_path: Path) -> list[dict[str, Any]]:
    """Returned content of every format round (think blocks already removed by the recorder), for failed and
    malformed outputs: what the model actually returned, never cleaned up."""
    rounds: list[dict[str, Any]] = []
    if not evidence_path.exists():
        return rounds
    starts: dict[str, dict[str, Any]] = {}
    for line in evidence_path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("kind") != "format_round":
            continue
        if r.get("event") == "start":
            starts[r["id"]] = r
        elif r.get("event") == "end":
            r = {**starts.get(r["id"], {}), **r}
            rounds.append({k: r.get(k) for k in ("round", "is_repair", "thinking", "outcome", "finish_reason",
                                                   "provider_truncated", "completion_tokens", "returned_content",
                                                   "parse_errors", "error_kind", "exception") if k in r})
    return rounds


async def generate(args: argparse.Namespace) -> int:
    from app.agents.orchestrator import Orchestrator, SolveInput
    from app.config import get_settings
    from app.container import build_container
    from app.diagnostics import evidence, spend_guard
    from app.solvers import prompts
    from scripts.diagnose_solve import secret_values

    problems = check_manifest(args.manifest.read_text(encoding="utf-8"), args.expect_sha256)
    settings = get_settings()
    if not args.dry_run:
        preflight_or_refuse(settings)
    session = read_session(args.session)
    args.out.mkdir(parents=True, exist_ok=True)
    if args.dry_run:
        for p in problems:
            print(f"plan: {p['key']} {p['id']} topic={p['topic']} input={p['input_sha256'][:16]}")
        return 0
    container = build_container(settings)
    try:
        assert container.gateway is not None
        for p in problems:
            if any(r["key"] == p["key"] for r in session["generation_runs"]):
                print(f"{p['key']}: already registered, never rerun")
                continue
            usage = await session_usage(container, session)
            if len(session["generation_runs"]) >= MAX_GENERATION_RUNS:
                print("STOP: generation run limit reached")
                break
            if usage["requests"] >= GENERATION_PHASE_MAX_REQUESTS:
                print("STOP: generation phase request limit reached")
                break
            job_id = uuid.uuid4()
            run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{p['key']}"
            session["generation_runs"].append({"key": p["key"], "id": p["id"], "job_id": str(job_id),
                                               "run_id": run_id, "started_at": now(), "outcome": "started"})
            write_session(args.session, session)  # registered BEFORE the first request
            guard = SessionGuard(CAP_SGD, usage["spent_or_reserved_sgd"], usage["requests"],
                                 GENERATION_PHASE_MAX_REQUESTS, GENERATION_PURPOSES)
            gateway = RecordingGateway(container.gateway, problem_prompts={
                prompts.formalize_user(p["problem_text"]), prompts.solve_user(p["problem_text"])})
            orchestrator = Orchestrator(
                gateway, max_revisions=0, question_budget_sgd=settings.question_budget_sgd,  # type: ignore[arg-type]
                escalate_thinking=settings.solve_escalate_thinking,
                time_budget_seconds=settings.solve_time_budget_seconds,
                geometry_thinking_first=settings.solve_geometry_thinking_first, critic=False,
                call_timeout_seconds=settings.solve_call_timeout_seconds, editor=False)
            evidence_path = args.out / "evidence" / run_id / "evidence.jsonl"
            recorder = evidence.Recorder(evidence_path, run_id, secrets=secret_values(settings))
            started, outcome, error = time.monotonic(), None, None
            try:
                with spend_guard.guarding(guard), evidence.recording(recorder), \
                        evidence.span("diagnostic_run", item=p["id"], job_id=job_id):
                    outcome = await orchestrator.run_solve(SolveInput(p["problem_text"], [p["topic"]], None, job_id))
            except Exception as exc:  # recorded as a failed generation; never retried
                error = {"type": type(exc).__name__, "code": getattr(exc, "code", None), "message": str(exc)[:300]}
            best = outcome.best if outcome is not None else None
            record = {
                "key": p["key"], "id": p["id"], "input_sha256": p["input_sha256"], "job_id": str(job_id),
                "run_id": run_id, "seconds": round(time.monotonic() - started, 1), "run_error": error,
                "state": outcome.state.value if outcome else None,
                "error_code": outcome.error_code if outcome else None,
                "attempts": outcome.attempts if outcome else None,
                "solution": best.solution.model_dump(mode="json") if best else None,
                "solution_digest": digest(best.solution) if best else None,
                "verification_status": best.status if best else None,
                "verdicts": [v.model_dump(mode="json") for v in best.verdicts] if best else None,
                "deterministic_defects": list(best.defects) if best else None,
                "curriculum": best.curriculum.status if best and best.curriculum else None,
                "acceptance_without_examiner": outcome.acceptance.record() if outcome and outcome.acceptance else None,
                "formalization_parts": len(outcome.formalization.parts) if outcome and outcome.formalization else 0,
                "trace": outcome.trace if outcome else None,
                "cost_sgd_reported": str(outcome.cost_sgd) if outcome else None,
                "requests_sent": gateway.sent, "guard": guard.snapshot(),
                "ledger_rows": await ledger_rows(container, job_id),
                "returned_rounds": returned_rounds(evidence_path),
                "evidence_records": recorder.records_written, "evidence_error": recorder.error}
            (args.out / f"{p['key']}.json").write_text(json.dumps(record, ensure_ascii=False, indent=1, default=str),
                                                      encoding="utf-8")
            session["generation_runs"][-1].update(
                finished_at=now(), outcome=("error" if error else record["state"]),
                usable=bool(best and best.solution.solved), solution_digest=record["solution_digest"])
            write_session(args.session, session)
            print(f"{p['key']} {p['id']}: state={record['state']} error={error and error['type']} "
                  f"usable={session['generation_runs'][-1]['usable']} status={record['verification_status']} "
                  f"requests={len(record['ledger_rows'])} {record['seconds']}s", flush=True)
        usage = await session_usage(container, session)
        print(f"session after generation: requests={usage['requests']} spent_or_reserved="
              f"{usage['spent_or_reserved_sgd']} open={usage['open_reservations']}")
    finally:
        await container.aclose()
    return 0


# --- phase 2: paired examiner judgements ------------------------------------------------------------------------------

def arm_notes(arm: str, claims: modular_claims.Analysis, equalities: equality_claims.Analysis) -> list[str]:
    """Modular notes always; equality notes appended in ON only (never truncating the modular ones)."""
    return modular_claims.examiner_notes(claims) + (equality_claims.examiner_notes(equalities) if arm == "ON" else [])


def arm_equalities(arm: str, equalities: equality_claims.Analysis) -> equality_claims.Analysis:
    return equalities if arm == "ON" else equality_claims.Analysis()


def check_frozen(lessons_raw: str, expect_lessons: str, plan_raw: str, expect_plan: str) -> list[str]:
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
    if plan.get("rubric_a_sha256") != RUBRIC_A_SHA256 or sha256(CRITIC_SYSTEM) != RUBRIC_A_SHA256:
        problems.append("rubric A differs from the frozen text")
    if plan.get("equality_source_sha256") != EQUALITY_SOURCE_SHA256 or equality_source_sha256() != \
            EQUALITY_SOURCE_SHA256:
        problems.append("equality checker differs from the frozen code")
    keys = {lesson["key"] for lesson in lessons}
    order = plan.get("order", [])
    if {e["lesson"] for e in order} != keys or any(e["arm"] not in ARMS for e in order) or \
            sorted((e["lesson"], e["arm"]) for e in order) != sorted((k, a) for k in keys for a in ARMS):
        problems.append("plan is not exactly one judgement per arm per lesson")
    if len(order) > MAX_JUDGMENTS:
        problems.append("plan has more judgements than the session allows")
    if set(plan.get("inputs", {})) != keys:
        problems.append("plan has no frozen examiner inputs for every lesson")
    return problems


async def precompute(lessons: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Both analyses ONCE per lesson (the app's bounded child-process runs), and both arms' examiner inputs."""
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


async def judge(args: argparse.Namespace) -> int:
    from app.config import get_settings
    from app.container import build_container
    from app.diagnostics.spend_guard import guarding
    from app.providers.gateway import CallContext
    from app.verification import acceptance as acceptance_policy

    lessons_raw, plan_raw = args.lessons.read_text(encoding="utf-8"), args.plan.read_text(encoding="utf-8")
    problems = check_frozen(lessons_raw, args.expect_lessons_sha256, plan_raw, args.expect_plan_sha256)
    if problems:
        print("REFUSED: " + "; ".join(problems), file=sys.stderr)
        return 3
    settings = get_settings()
    if not args.dry_run:
        preflight_or_refuse(settings)
    session = read_session(args.session)
    lessons = {lesson["key"]: lesson for lesson in json.loads(lessons_raw)["lessons"]}
    plan = json.loads(plan_raw)
    analyses, records = await precompute(lessons)
    changed = [k for k in lessons if records[k]["user_sha256"] != plan["inputs"][k]]
    if changed:
        print(f"REFUSED: examiner inputs differ from the frozen ones for {changed}", file=sys.stderr)
        return 3
    report: dict[str, Any] = {"session_id": session["session_id"], "lessons_sha256": args.expect_lessons_sha256,
                              "plan_sha256": args.expect_plan_sha256, "rubric_a_sha256": RUBRIC_A_SHA256,
                              "equality_source_sha256": EQUALITY_SOURCE_SHA256, "limits": LIMITS,
                              "dry_run": args.dry_run, "analyses": records, "judgements": []}

    def save() -> None:
        tmp = args.out.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(args.out)

    if args.dry_run:
        report["judgements"] = [{**e, "examiner": "not_called (dry run)",
                                 "user_sha256": records[e["lesson"]]["user_sha256"][e["arm"]]} for e in plan["order"]]
        save()
        return 0
    container = build_container(settings)
    try:
        usage = await session_usage(container, session)
        report["session_before"] = {k: str(v) for k, v in usage.items()}
        report["started_at"] = now()
        gateway = RecordingGateway(container.gateway)
        stopped = None
        for entry in plan["order"]:
            key, arm = entry["lesson"], entry["arm"]
            lesson = lessons[key]
            solution, claims, equalities = analyses[key]
            row: dict[str, Any] = {**entry, "reviewed_solution_digest": lesson["solution_digest"],
                                   "user_sha256": records[key]["user_sha256"][arm],
                                   "identical_input_control": records[key]["arms_identical"]}
            usage = await session_usage(container, session)
            if stopped is None and len(session["judgments"]) >= MAX_JUDGMENTS:
                stopped = "judgement limit reached"
            if stopped is None and usage["requests"] >= MAX_REQUESTS:
                stopped = "request limit reached"
            if stopped:
                row["examiner"] = f"not_run ({stopped})"
                report["judgements"].append(row)
                continue
            job_id = uuid.uuid4()
            session["judgments"].append({"seq": entry["seq"], "lesson": key, "arm": arm, "job_id": str(job_id),
                                         "started_at": now()})
            write_session(args.session, session)  # registered BEFORE the request
            guard = SessionGuard(CAP_SGD, usage["spent_or_reserved_sgd"], usage["requests"],
                                 MAX_REQUESTS, JUDGE_PURPOSES)
            gateway.expected = (sha256(CRITIC_SYSTEM), records[key]["user_sha256"][arm])
            sent0 = len(gateway.sent)
            started = time.monotonic()
            result, error = None, None
            try:
                with guarding(guard):
                    result = await critique_solution(gateway, CallContext("critique", None, job_id),  # type: ignore[arg-type]
                                                     lesson["problem_text"], solution, claims=claims,
                                                     equalities=arm_equalities(arm, equalities))
            except Exception as exc:  # recorded, the run stops
                error = f"{type(exc).__name__}: {str(exc)[:200]}"
                stopped = "runner error"
            row.update(seconds=round(time.monotonic() - started, 1), job_id=str(job_id),
                       sent=gateway.sent[sent0:], guard=guard.snapshot(),
                       ledger_rows=await ledger_rows(container, job_id))
            defects = records[key]["deterministic_defects"]
            if result is None:
                row["examiner"] = error or "unavailable"
                if guard.refused:
                    row["examiner"], stopped = "refused by the session guard", "session guard refusal"
                blocking = bool(defects)
            else:
                row["examiner"] = result.critique.model_dump(mode="json")
                blocking = bool(acceptance_policy.blocking_findings(result.critique, defects, []))
            row["acceptance_consequence"] = "withheld (blocking findings)" if blocking else \
                "not blocked by examiner or deterministic checks"
            session["judgments"][-1].update(finished_at=now(), outcome="error" if error else "done")
            write_session(args.session, session)
            report["judgements"].append(row)
            await asyncio.to_thread(save)
            verdict = row["examiner"] if isinstance(row["examiner"], str) else row["examiner"]["verdict"]
            print(f"{entry['seq']:>2} {key} {arm}: {verdict} requests={len(row['ledger_rows'])} "
                  f"{row['seconds']}s", flush=True)
        report["session_after"] = {k: str(v) for k, v in (await session_usage(container, session)).items()}
        report["finished_at"] = now()
    finally:
        await container.aclose()
        await asyncio.to_thread(save)
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init-session", help="create the ONE session file (refuses if it exists)")
    init.add_argument("--session", type=Path, required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--manifest", type=Path, required=True)
    gen.add_argument("--expect-sha256", required=True)
    gen.add_argument("--session", type=Path, required=True)
    gen.add_argument("--out", type=Path, required=True)
    gen.add_argument("--dry-run", action="store_true")
    jud = sub.add_parser("judge")
    jud.add_argument("--lessons", type=Path, required=True)
    jud.add_argument("--expect-lessons-sha256", required=True)
    jud.add_argument("--plan", type=Path, required=True)
    jud.add_argument("--expect-plan-sha256", required=True)
    jud.add_argument("--session", type=Path, required=True)
    jud.add_argument("--out", type=Path, required=True)
    jud.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    if args.command == "init-session":
        if args.session.exists():
            print("REFUSED: the session already exists (no replacement sessions)", file=sys.stderr)
            return 3
        write_session(args.session, new_session())
        print(f"session {json.loads(args.session.read_text())['session_id']} created")
        return 0
    return asyncio.run(generate(args) if args.command == "generate" else judge(args))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
