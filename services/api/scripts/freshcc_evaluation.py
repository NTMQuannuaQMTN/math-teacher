"""Fresh chain-context equality notes: first-attempt generation, then a paired examiner comparison, notes OFF vs ON
(2026-12-01, isolated development copy only).

    freeze     OFFLINE. Hashes of the frozen code, configuration, rubric A and inputs; pricing per tier; no provider.
    generate   LIVE (only through ../../isolated-live-freshcc.sh). One FIRST-ATTEMPT production solve per frozen
               problem, in manifest order: the app worker's Orchestrator with the app's settings, max_revisions=0, no
               examiner, no editor, confirmed topic (no classify). Formalize (+ its bounded parser repair) and ONE solve
               call (+ the gateway's bounded JSON repair and transport retries). Never rerun, never edited. After each
               run the FROZEN checker analyses the output offline and the predeclared stop rule is applied.
    preflight  OFFLINE. Assembles both arms' examiner messages for the frozen panel, verifies that equality notes are
               the only difference, records hashes, notes, endpoint statuses and the seeded schedule.
    judge      LIVE (only through the wrapper). The frozen schedule's examiner calls, nothing else.

Spending (one task session, `session.json`; spend is always read from the LEDGER rows of the session's job ids):
before EVERY provider request (retries and repairs included) the guard requires, for every cap that applies,
    spend + every pending request at its BOUND + the next request's BOUND  ≤  cap,
with caps total SGD 1.00 (generation and judging) and generation SGD 0.60. A request's BOUND is the price of
    input  = UTF-8 bytes of the call's messages + the schema + 2000 (template) + 31000 (a repair round's previous reply,
             at most 6000 characters × 4 bytes, its errors, 1500 characters × 4, and the instruction), and
    output = the effective max_tokens (the thinking allowance when thinking is requested, else min(max_tokens, the
             model's output limit)),
a strict upper bound (a token covers at least one byte), unlike the gateway reservation, which estimates the input.
No pricing or exchange rate: nothing is sent. A request without usage is charged its reservation by the gateway and
counted at its bound while pending. Every run or judgement is registered before its first request.

This runner never reads references, labels, assessments or expected findings, and sends none: generation requests must
carry exactly the production prompt built from the problem text alone; examiner requests must hash to the frozen inputs.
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
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.critic import CRITIC_SYSTEM, Critique, critique_solution
from app.diagnostics.evidence import digest
from app.diagnostics.spend_guard import SessionAllowanceExceeded, SpendGuard
from app.solvers.schemas import ModelSolution
from app.verification import equality_claims, modular_claims

API = Path(__file__).resolve().parents[1]
ISO = API.parents[1]
CAP_TOTAL = Decimal("1.00")
CAP_GENERATION = Decimal("0.60")
MAX_GENERATION_RUNS = 8
MAX_INVOCATIONS = 24
SEED = 202612012
EXPECTED_CHECKER_SHA256 = "2ac42310bc76ba440515cb73b96766ba392bdb31132d596c42a72feebc15ecd7"
RUBRIC_A_SHA256 = "bf7f17d93afca61bf1f407c26f6b059bd4a4d0135f2579b8764972e78f37a058"
GENERATION_PURPOSES = frozenset({"formalize", "solve"})
JUDGE_PURPOSES = frozenset({"critique"})
PROBLEM_FIELDS = {"key", "id", "problem_text", "topic", "input_sha256"}  # nothing else reaches the solver
ITEM_FIELDS = {"key", "problem_text", "solution", "solution_digest"}  # nothing else reaches the examiner
INPUT_MARGIN_TOKENS = 2000
REPAIR_INPUT_TOKENS = 6000 * 4 + 1500 * 4 + 1000
STOP_RULE = {"note_bearing": 4, "clean": 3}  # generation stops once both counts are reached (or 8 runs, or a cap)
KEY_FILES = ["app/verification/equality_claims.py", "app/tools/expr.py", "app/verification/modular_claims.py",
             "app/agents/critic.py", "app/verification/acceptance.py", "app/solvers/prompts.py",
             "app/agents/orchestrator.py", "app/providers/gateway.py", "app/providers/soclaas.py",
             "app/providers/catalog.py", "app/config.py", "app/tools/sandbox.py", "app/billing/budget.py",
             "app/diagnostics/spend_guard.py", "app/solvers/schemas.py", "config/models.json",
             "scripts/freshcc_evaluation.py", "scripts/frozen_offon_evaluation.py",
             "scripts/fresh_algebra_evaluation.py", "scripts/examiner_live_validation.py"]
SETTINGS_FIELDS = ["soclaas_timeout_seconds", "soclaas_max_retries", "question_budget_sgd", "solve_max_revisions",
                   "solve_critic_enabled", "solve_editor_enabled", "solve_escalate_thinking",
                   "solve_time_budget_seconds", "solve_call_timeout_seconds", "solve_geometry_thinking_first",
                   "budget_timezone", "fx_usd_to_sgd"]


def sha256(data: str | bytes) -> str:
    return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def tree_hash(root: Path, pattern: str) -> str:
    h = hashlib.sha256()
    for path in sorted(root.rglob(pattern)):
        if "__pycache__" in path.parts:
            continue
        h.update(str(path.relative_to(root)).encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def frozen_hashes() -> dict[str, str]:
    hashes = {f: sha256((API / f).read_bytes()) for f in KEY_FILES}
    hashes["app/** (tree)"] = tree_hash(API / "app", "*.py")
    hashes["config/** (tree)"] = tree_hash(API / "config", "*")
    hashes["CRITIC_SYSTEM"] = sha256(CRITIC_SYSTEM)
    for f in ("isolated.sh", "isolated-live-freshcc.sh"):
        hashes[f] = sha256((ISO / f).read_bytes())
    return hashes


# --- spending ---------------------------------------------------------------------------------------------------------

class TaskGuard(SpendGuard):
    """Refuses a request unless, for EVERY cap, its prior spend + this process's charges + every pending request at its
    BOUND + this request's BOUND stays within it; purposes are allow-listed."""

    def __init__(self, caps: dict[str, tuple[Decimal, Decimal]], purposes: frozenset[str]) -> None:
        total_cap, total_prior = caps["total"]
        super().__init__(total_cap, total_prior)
        self.caps = caps
        self.purposes = purposes
        self.bound = Decimal(0)  # set by the gateway wrapper before each structured call
        self._next = Decimal(0)
        self.log: list[dict[str, str]] = []

    def total_for(self, name: str) -> Decimal:
        return self.caps[name][1] + self.charged + sum(self.pending.values(), Decimal(0))

    def before_reserve(self, amount: Decimal, *, purpose: str, model: str) -> None:
        bound = max(Decimal(amount), self.bound)
        why = None if purpose in self.purposes else "purpose not allowed"
        totals = {name: self.total_for(name) for name in self.caps}
        if why is None:
            over = [n for n, (cap, _) in self.caps.items() if totals[n] + bound > cap]
            why = f"cap: {', '.join(over)}" if over else None
        self.log.append({"purpose": purpose, "reservation_sgd": str(amount), "bound_sgd": str(bound),
                         **{f"{n}_before_sgd": str(t) for n, t in totals.items()}, "decision": why or "allowed"})
        if why:
            self.refused.append({"purpose": purpose, "model": model, "bound_sgd": str(bound), "why": why})
            raise SessionAllowanceExceeded(details={"purpose": purpose, "why": why})
        self.requests += 1
        self._next = bound

    def reserved(self, reservation_id: uuid.UUID, amount: Decimal) -> None:
        self.pending[reservation_id] = max(Decimal(amount), self._next)  # pending at its BOUND until settled

    def snapshot(self) -> dict[str, Any]:
        return {**super().snapshot(), "caps": {n: [str(c), str(p)] for n, (c, p) in self.caps.items()},
                "purposes_allowed": sorted(self.purposes)}


def cap_refused(guard: TaskGuard) -> bool:
    """A CAP refusal stops the task. A purpose refusal does not: the allowlist refuses, before anything is reserved or
    sent, a stage this task excludes (the solver's automatic hints), exactly as the established runner does."""
    return any(r["why"].startswith("cap") for r in guard.refused)


def request_bound(spec: Any, fx: Decimal, messages: list[Any], schema_bytes: int, max_tokens: int,
                  thinking: bool | None) -> tuple[Decimal, int, int]:
    """(bound in SGD, input tokens bound, output tokens bound) of one structured call's every round."""
    from app.providers.catalog import cost_sgd

    if spec.pricing is None or fx is None:
        raise RuntimeError("no pricing or exchange rate: no charge bound, nothing may be sent")
    output = (spec.thinking_max_output_tokens or spec.max_output_tokens) if thinking else \
        min(max_tokens, spec.max_output_tokens)
    message_bytes = sum(len(m.content.encode()) if isinstance(m.content, str) else
                        len(json.dumps(m.content, default=str).encode()) for m in messages)
    input_tokens = message_bytes + schema_bytes + INPUT_MARGIN_TOKENS + REPAIR_INPUT_TOKENS
    return Decimal(cost_sgd(spec, input_tokens, output, fx)), input_tokens, output


class BoundGateway:
    """Pass-through to the real gateway: sets the request bound, records what is sent (hashes and parameters, never
    the credential) and refuses anything but the frozen inputs."""

    def __init__(self, inner: Any, guard: TaskGuard, fx: Decimal, *, problem_prompts: set[str] | None = None,
                 expected: tuple[str, str] | None = None) -> None:
        self.inner, self.guard, self.fx = inner, guard, fx
        self.problem_prompts, self.expected = problem_prompts, expected
        self.sent: list[dict[str, Any]] = []

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    async def structured(self, **kwargs: Any) -> Any:
        messages = kwargs["messages"]
        texts = [m.content if isinstance(m.content, str) else json.dumps(m.content, default=str) for m in messages]
        record: dict[str, Any] = {
            "purpose": kwargs["ctx"].purpose, "system_sha256": sha256(texts[0]) if messages[0].role == "system" else "",
            "last_user_sha256": sha256(texts[-1]),
            "parameters": {k: kwargs.get(k) for k in ("tier", "schema_name", "max_tokens", "temperature", "thinking",
                                                      "timeout_seconds", "max_retries")}}
        self.sent.append(record)
        if self.expected is not None and (record["system_sha256"], record["last_user_sha256"]) != self.expected:
            record["refused"] = "not the frozen examiner input"
            raise RuntimeError("examiner input differs from the frozen one; not sent")
        if self.problem_prompts is not None and record["purpose"] in GENERATION_PURPOSES:
            first_user = next((t for m, t in zip(messages, texts, strict=True) if m.role == "user"), None)
            if first_user not in self.problem_prompts:
                record["refused"] = "first user message is not the production prompt of the problem"
                raise RuntimeError("generation request carries more than the problem; not sent")
        spec = self.inner.catalog.for_tier(kwargs["tier"])
        schema_bytes = len(json.dumps(kwargs["output"].model_json_schema()).encode())
        bound, in_tokens, out_tokens = request_bound(spec, self.fx, messages, schema_bytes, kwargs["max_tokens"],
                                                     kwargs.get("thinking"))
        self.guard.bound = bound
        record.update(model=spec.id, bound_sgd=str(bound), bound_input_tokens=in_tokens, bound_output_tokens=out_tokens)
        return await self.inner.structured(**kwargs)


# --- the session (ledger is the source of truth) ----------------------------------------------------------------------

def read_session(path: Path) -> dict[str, Any]:
    if path.exists():
        session: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        if session.get("caps") != {"total": str(CAP_TOTAL), "generation": str(CAP_GENERATION)}:
            raise SystemExit("REFUSED: the session file's caps are not the frozen ones")
        return session
    return {"task": "fresh chain-context OFF/ON", "created_at": now(),
            "caps": {"total": str(CAP_TOTAL), "generation": str(CAP_GENERATION)}, "generation_runs": [],
            "judgments": []}


def write_session(path: Path, session: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(session, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


async def usage(container: Any, session: dict[str, Any], generation_only: bool = False) -> dict[str, Any]:
    from scripts.fresh_algebra_evaluation import session_usage

    view = {"generation_runs": session["generation_runs"], "judgments": [] if generation_only else
            session["judgments"]}
    return await session_usage(container, view)


# --- freeze -----------------------------------------------------------------------------------------------------------

def effective_config(settings: Any) -> dict[str, Any]:
    from app.providers.catalog import ModelCatalog

    catalog = ModelCatalog.load(API / "config" / "models.json")
    tiers = {}
    for tier in ("reasoning", "fast"):
        spec = catalog.for_tier(tier)
        tiers[tier] = {"model": spec.id, "max_output_tokens": spec.max_output_tokens,
                       "thinking_max_output_tokens": spec.thinking_max_output_tokens,
                       "structured_output": spec.structured_output,
                       "pricing": None if spec.pricing is None else {
                           "currency": spec.pricing.currency, "input_per_mtok": str(spec.pricing.input_per_mtok),
                           "output_per_mtok": str(spec.pricing.output_per_mtok)}}
    return {"settings": {k: str(getattr(settings, k)) for k in SETTINGS_FIELDS}, "tiers": tiers,
            "generation_overrides": {"max_revisions": 0, "critic": False, "editor": False,
                                     "topics": "algebra, confirmed (no classify call)"},
            "examiner": {"rubric": "A (CRITIC_SYSTEM)", "rubric_sha256": sha256(CRITIC_SYSTEM)}}


def freeze(args: argparse.Namespace) -> int:
    from app.config import get_settings

    settings = get_settings()
    problems: list[str] = []
    if sha256((API / KEY_FILES[0]).read_bytes()) != EXPECTED_CHECKER_SHA256:
        problems.append("equality checker is not the reported candidate 2ac42310…")
    if sha256(CRITIC_SYSTEM) != RUBRIC_A_SHA256:
        problems.append("rubric A differs")
    config = effective_config(settings)
    if config["tiers"]["reasoning"]["pricing"] is None or settings.fx_usd_to_sgd is None:
        problems.append("no pricing or exchange rate for the reasoning tier")
    inputs = {str(p): sha256(p.read_bytes()) for p in args.inputs}
    record = {"frozen_at": now(), "frozen": frozen_hashes(), "inputs_sha256": inputs, "config": config,
              "caps": {"total_sgd": str(CAP_TOTAL), "generation_sgd": str(CAP_GENERATION)},
              "limits": {"max_generation_runs": MAX_GENERATION_RUNS, "max_invocations": MAX_INVOCATIONS,
                         "stop_rule": STOP_RULE, "seed": SEED},
              "bound": {"input_margin_tokens": INPUT_MARGIN_TOKENS, "repair_input_tokens": REPAIR_INPUT_TOKENS},
              "problems": problems}
    args.out.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    print("freeze problems:", problems or "none")
    return 0 if not problems else 3


def check_frozen(frozen_path: Path) -> dict[str, Any]:
    from app.config import get_settings

    record: dict[str, Any] = json.loads(frozen_path.read_text(encoding="utf-8"))
    if record["problems"] or frozen_hashes() != record["frozen"]:
        raise SystemExit("REFUSED: frozen code, configuration or wrapper changed since `freeze`")
    if effective_config(get_settings()) != record["config"]:
        raise SystemExit("REFUSED: the effective configuration differs from the frozen one")
    for path, digest_ in record["inputs_sha256"].items():
        if sha256(Path(path).read_bytes()) != digest_:
            raise SystemExit(f"REFUSED: frozen input changed: {path}")
    return record


# --- generation -------------------------------------------------------------------------------------------------------

def check_manifest(raw: str) -> list[dict[str, Any]]:
    manifest = json.loads(raw)
    if manifest.get("equality_source_sha256") != EXPECTED_CHECKER_SHA256:
        raise SystemExit("REFUSED: the manifest was frozen with another checker")
    problems = manifest["problems"]
    if len(problems) > MAX_GENERATION_RUNS:
        raise SystemExit("REFUSED: more problems than generation runs")
    for p in problems:
        if set(p) != PROBLEM_FIELDS or sha256(p["problem_text"]) != p["input_sha256"]:
            raise SystemExit(f"REFUSED: problem {p.get('key')} has unexpected fields or a changed text")
    return list(problems)


async def checker_summary(problem_text: str, solution: ModelSolution) -> dict[str, Any]:
    """The FROZEN checker on an untouched output (bounded entry points, as the app runs them)."""
    claims = await modular_claims.analyse_bounded(solution)
    equalities = await equality_claims.analyse_bounded(problem_text, solution)
    notes = equality_claims.examiner_notes(equalities)
    return {"equality_status": equalities.status, "endpoint_status": equalities.endpoint_status,
            "modular_status": claims.status, "equality_notes": notes,
            "modular_notes": modular_claims.examiner_notes(claims),
            "reportable": [{"step": c.step, "part": c.part, "claim": c.claim, "chain": c.chain}
                           for c in equalities.checks if c.reportable]}


def coverage(records: list[dict[str, Any]]) -> dict[str, int]:
    usable = [r for r in records if r.get("usable") and (r.get("checker") or {}).get("equality_status") == "complete"]
    return {"usable": len(usable),
            "note_bearing": sum(bool(r["checker"]["equality_notes"]) for r in usable),
            "clean": sum(not r["checker"]["equality_notes"] for r in usable)}


def stop_reached(cov: dict[str, int]) -> bool:
    return cov["note_bearing"] >= STOP_RULE["note_bearing"] and cov["clean"] >= STOP_RULE["clean"]


async def generate(args: argparse.Namespace) -> int:
    from app.agents.orchestrator import Orchestrator, SolveInput
    from app.config import get_settings
    from app.container import build_container
    from app.diagnostics import evidence, spend_guard
    from app.solvers import prompts
    from scripts.diagnose_solve import secret_values
    from scripts.examiner_live_validation import preflight as isolation_preflight
    from scripts.fresh_algebra_evaluation import ledger_rows, returned_rounds

    check_frozen(args.frozen)
    problems = check_manifest(args.manifest.read_text(encoding="utf-8"))
    settings = get_settings()
    trouble = isolation_preflight(settings)
    if trouble:
        raise SystemExit("REFUSED (isolation): " + "; ".join(trouble))
    session = read_session(args.session)
    args.out.mkdir(parents=True, exist_ok=True)
    records = [json.loads((args.out / f"{r['key']}.json").read_text(encoding="utf-8"))
               for r in session["generation_runs"] if (args.out / f"{r['key']}.json").exists()]
    container = build_container(settings)
    try:
        assert container.gateway is not None
        fx = Decimal(settings.fx_usd_to_sgd) if settings.fx_usd_to_sgd is not None else None
        if fx is None:
            raise SystemExit("REFUSED: no exchange rate")
        before = await usage(container, session)
        if before["open_reservations"]:
            raise SystemExit("REFUSED: open reservations in the task session")
        for p in problems:
            if any(r["key"] == p["key"] for r in session["generation_runs"]):
                print(f"{p['key']}: already registered, never rerun")
                continue
            if len(session["generation_runs"]) >= MAX_GENERATION_RUNS:
                print("STOP: generation run limit")
                break
            cov = coverage(records)
            if stop_reached(cov) and not args.past_proxy_stop:
                print(f"STOP: coverage reached {cov}")
                break
            check_frozen(args.frozen)  # re-checked before every run
            total, gen = await usage(container, session), await usage(container, session, generation_only=True)
            guard = TaskGuard({"total": (CAP_TOTAL, total["spent_or_reserved_sgd"]),
                               "generation": (CAP_GENERATION, gen["spent_or_reserved_sgd"])}, GENERATION_PURPOSES)
            gateway = BoundGateway(container.gateway, guard, fx, problem_prompts={
                prompts.formalize_user(p["problem_text"]), prompts.solve_user(p["problem_text"])})
            job_id = uuid.uuid4()
            run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{p['key']}"
            session["generation_runs"].append({"key": p["key"], "id": p["id"], "job_id": str(job_id),
                                               "run_id": run_id, "started_at": now(), "outcome": "started"})
            write_session(args.session, session)  # registered BEFORE the first request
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
            except Exception as exc:  # a failed generation: recorded, never retried
                error = {"type": type(exc).__name__, "code": getattr(exc, "code", None), "message": str(exc)[:300]}
            best = outcome.best if outcome is not None else None
            usable = bool(best and best.solution.solved)
            record: dict[str, Any] = {
                "key": p["key"], "id": p["id"], "input_sha256": p["input_sha256"], "job_id": str(job_id),
                "run_id": run_id, "seconds": round(time.monotonic() - started, 1), "run_error": error,
                "state": outcome.state.value if outcome else None,
                "error_code": outcome.error_code if outcome else None,
                "attempts": outcome.attempts if outcome else None, "usable": usable,
                "solution": best.solution.model_dump(mode="json") if best else None,
                "solution_digest": digest(best.solution) if best else None,
                "verification_status": best.status if best else None,
                "deterministic_defects": list(best.defects) if best else None,
                "acceptance_without_examiner": outcome.acceptance.record() if outcome and outcome.acceptance else None,
                "trace": outcome.trace if outcome else None,
                "requests_sent": gateway.sent, "guard": {**guard.snapshot(), "log": guard.log},
                "ledger_rows": await ledger_rows(container, job_id),
                "returned_rounds": returned_rounds(evidence_path), "evidence_error": recorder.error}
            if usable and best is not None:
                record["checker"] = await checker_summary(p["problem_text"], best.solution)  # offline, frozen
            (args.out / f"{p['key']}.json").write_text(json.dumps(record, ensure_ascii=False, indent=1, default=str),
                                                      encoding="utf-8")
            records.append(record)
            session["generation_runs"][-1].update(finished_at=now(), outcome="error" if error else record["state"],
                                                  usable=usable, solution_digest=record["solution_digest"])
            write_session(args.session, session)
            charged = sum(Decimal(r["charged_sgd"] or 0) for r in record["ledger_rows"])
            notes = len((record.get("checker") or {}).get("equality_notes", []))
            print(f"{p['key']}: state={record['state']} usable={usable} requests={len(record['ledger_rows'])} "
                  f"charged={charged} notes={notes} {record['seconds']}s", flush=True)
            if cap_refused(guard):
                print("STOP: a cap guard refusal")
                break
        after = await usage(container, session)
        summary = {"finished_at": now(), "coverage": coverage(records), "session_total": {k: str(v) for k, v in
                                                                                         after.items()},
                   "frozen_unchanged": frozen_hashes() == json.loads(args.frozen.read_text())["frozen"]}
        (args.out / "generation-summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
        print(json.dumps(summary))
    finally:
        await container.aclose()
    return 0


# --- examiner comparison ----------------------------------------------------------------------------------------------

def endpoint_rows(equalities: equality_claims.Analysis) -> list[dict[str, Any]]:
    rows = []
    for c in equalities.checks:
        if c.reportable:
            chain = c.chain or {}
            rows.append({"step": c.step, "claim": c.claim, "chain_id": chain.get("id"), "link": chain.get("link"),
                         "links": chain.get("links"), "endpoints": chain.get("endpoints")})
    return rows


async def preflight(args: argparse.Namespace) -> int:
    from app.providers.catalog import ModelCatalog
    from scripts.frozen_offon_evaluation import analyse, schedule, verify_inputs

    check_frozen(args.frozen)
    raw = args.lessons.read_text(encoding="utf-8")
    items = {it["key"]: it for it in json.loads(raw)["items"]}
    problems: list[str] = []
    if any(set(it) != ITEM_FIELDS for it in items.values()):
        problems.append("an item carries fields other than the examiner inputs")
    analyses, records = await analyse(items)
    problems += verify_inputs(records)
    plan = schedule(sorted(items), SEED)
    if len(plan) > MAX_INVOCATIONS:
        problems.append("more invocations than allowed")
    spec = ModelCatalog.load(API / "config" / "models.json").for_tier("reasoning")
    from app.config import get_settings
    settings = get_settings()
    schema_bytes = len(json.dumps(Critique.model_json_schema()).encode())
    inputs = {}
    for key, r in records.items():
        _, _, equalities = analyses[key]
        lengths = {arm: len(r["_user"][arm].encode()) for arm in ("OFF", "ON")}
        bound_on = request_bound(spec, Decimal(str(settings.fx_usd_to_sgd)),
                                 [SimpleNamespace(content=CRITIC_SYSTEM), SimpleNamespace(content=r["_user"]["ON"])],
                                 schema_bytes, 4000, False)
        if lengths["ON"] + len(CRITIC_SYSTEM.encode()) + schema_bytes + 4000 > spec.context_window:
            problems.append(f"{key}: the ON input may not fit the context window")
        inputs[key] = {**{k: v for k, v in r.items() if k != "_user"}, "user_bytes": lengths,
                       "endpoint_rows": endpoint_rows(equalities), "request_bound_sgd_on": str(bound_on[0])}
    manifest = {"created_at": now(), "lessons_sha256": sha256(raw), "frozen_sha256": sha256(args.frozen.read_bytes()),
                "caps": {"total_sgd": str(CAP_TOTAL)}, "max_invocations": MAX_INVOCATIONS, "seed": SEED,
                "inputs": inputs, "schedule": plan, "preflight_problems": problems}
    args.out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for key, r in sorted(inputs.items()):
        diff = "identical (variability control)" if r["identical_arms"] else f"+{len(r['equality_notes'])} notes"
        print(f"{key}: OFF {r['user_sha256']['OFF'][:12]} ON {r['user_sha256']['ON'][:12]} {diff} "
              f"bytes {r['user_bytes']}")
    print("preflight problems:", problems or "none")
    return 0 if not problems else 3


async def judge(args: argparse.Namespace) -> int:
    from app.config import get_settings
    from app.container import build_container
    from app.diagnostics import evidence
    from app.diagnostics.spend_guard import guarding
    from app.providers.gateway import CallContext
    from scripts.diagnose_solve import secret_values
    from scripts.examiner_live_validation import preflight as isolation_preflight
    from scripts.fresh_algebra_evaluation import ledger_rows, returned_rounds
    from scripts.frozen_offon_evaluation import analyse, arm_equalities

    check_frozen(args.frozen)
    raw = args.lessons.read_text(encoding="utf-8")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if sha256(raw) != manifest["lessons_sha256"] or manifest["preflight_problems"] or \
            manifest["frozen_sha256"] != sha256(args.frozen.read_bytes()) or \
            len(manifest["schedule"]) > MAX_INVOCATIONS:
        raise SystemExit("REFUSED: lessons, preflight, frozen record or limits are not the frozen ones")
    settings = get_settings()
    trouble = isolation_preflight(settings)
    if trouble:
        raise SystemExit("REFUSED (isolation): " + "; ".join(trouble))
    items = {it["key"]: it for it in json.loads(raw)["items"]}
    analyses, records = await analyse(items)
    if any({a: records[k]["user_sha256"][a] for a in ("OFF", "ON")} != manifest["inputs"][k]["user_sha256"]
           for k in items):
        raise SystemExit("REFUSED: examiner inputs differ from the frozen ones")
    session = read_session(args.session)
    report: dict[str, Any] = {"started_at": now(), "manifest_sha256": sha256(args.manifest.read_bytes()),
                              "judgements": []}

    def save() -> None:
        write_session(args.session, session)
        tmp = args.out.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(args.out)

    container = build_container(settings)
    try:
        assert container.gateway is not None
        if settings.fx_usd_to_sgd is None:
            raise SystemExit("REFUSED: no exchange rate")
        fx = Decimal(settings.fx_usd_to_sgd)
        before = await usage(container, session)
        if before["open_reservations"]:
            raise SystemExit("REFUSED: open reservations in the task session")
        report["session_before"] = {k: str(v) for k, v in before.items()}
        done = {(j["item"], j["arm"], j["rep"]) for j in session["judgments"]}
        stopped: str | None = None
        current_rep = 0
        for entry in manifest["schedule"]:
            key, arm, rep = entry["item"], entry["arm"], entry["rep"]
            if rep != current_rep:
                current_rep = rep
                try:
                    check_frozen(args.frozen)
                except SystemExit as exc:
                    stopped = str(exc)
            row: dict[str, Any] = {**entry, "solution_digest": items[key]["solution_digest"],
                                   "user_sha256": records[key]["user_sha256"][arm],
                                   "identical_arms": records[key]["identical_arms"]}
            if (key, arm, rep) in done or stopped:
                row["examiner"] = "not_run (" + ("already registered: never rerun" if not stopped else stopped) + ")"
                report["judgements"].append(row)
                continue
            total = await usage(container, session)
            guard = TaskGuard({"total": (CAP_TOTAL, total["spent_or_reserved_sgd"])}, JUDGE_PURPOSES)
            gateway = BoundGateway(container.gateway, guard, fx,
                                   expected=(sha256(CRITIC_SYSTEM), records[key]["user_sha256"][arm]))
            job_id = uuid.uuid4()
            session["judgments"].append({**entry, "job_id": str(job_id), "started_at": now()})
            save()  # registered BEFORE its first request
            solution, claims, equalities = analyses[key]
            run_id = f"{entry['seq']:02d}-{key}-{arm}{rep}"
            evidence_path = args.out.parent / "evidence" / run_id / "evidence.jsonl"
            recorder = evidence.Recorder(evidence_path, run_id, secrets=secret_values(settings))
            started, result, error = time.monotonic(), None, None
            try:
                with guarding(guard), evidence.recording(recorder), evidence.span("examiner_freshcc", item=key,
                                                                                  arm=arm, rep=rep):
                    result = await critique_solution(gateway, CallContext("critique", None, job_id),  # type: ignore[arg-type]
                                                     items[key]["problem_text"], solution, claims=claims,
                                                     equalities=arm_equalities(arm, equalities))
            except Exception as exc:
                error, stopped = f"{type(exc).__name__}: {str(exc)[:200]}", "runner error"
            row.update(job_id=str(job_id), seconds=round(time.monotonic() - started, 1), sent=gateway.sent,
                       guard={**guard.snapshot(), "log": guard.log}, ledger_rows=await ledger_rows(container, job_id),
                       returned_rounds=[{k: v for k, v in r.items() if k != "returned_content"} | {
                           "returned_chars": (r.get("returned_content") or {}).get("chars_total")}
                           for r in returned_rounds(evidence_path)])
            if result is None:
                row["examiner"] = error or "unavailable"
                if cap_refused(guard):
                    row["examiner"], stopped = "refused by the cap guard", "cap guard refusal"
            else:
                row["examiner"] = result.critique.model_dump(mode="json")
            session["judgments"][-1].update(finished_at=now(), outcome="error" if error else "done")
            report["judgements"].append(row)
            save()
            verdict = row["examiner"] if isinstance(row["examiner"], str) else row["examiner"]["verdict"]
            print(f"{entry['seq']:>2} r{rep} {key} {arm}: {verdict} requests={len(row['ledger_rows'])} "
                  f"charged={sum(Decimal(r['charged_sgd'] or 0) for r in row['ledger_rows'])} {row['seconds']}s",
                  flush=True)
        try:
            check_frozen(args.frozen)
            report["frozen_at_end_unchanged"] = True
        except SystemExit:
            report["frozen_at_end_unchanged"] = False
        report["session_after"] = {k: str(v) for k, v in (await usage(container, session)).items()}
        report["finished_at"] = now()
    finally:
        await container.aclose()
        save()
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    fr = sub.add_parser("freeze")
    fr.add_argument("--inputs", type=Path, nargs="+", required=True)
    fr.add_argument("--out", type=Path, required=True)
    for name in ("generate", "preflight", "judge"):
        p = sub.add_parser(name)
        p.add_argument("--frozen", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
        if name == "generate":
            p.add_argument("--manifest", type=Path, required=True)
            p.add_argument("--session", type=Path, required=True)
            # The stop rule counts no-note outputs as a PROXY for valid controls. When the frozen review finds fewer
            # than 2 valid controls, the selection rule's coverage is not met: continue in the predeclared order,
            # still at most MAX_GENERATION_RUNS runs, one attempt per problem, never rerun, under both caps.
            p.add_argument("--past-proxy-stop", action="store_true")
        else:
            p.add_argument("--lessons", type=Path, required=True)
        if name == "judge":
            p.add_argument("--manifest", type=Path, required=True)
            p.add_argument("--session", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        return freeze(args)
    return asyncio.run({"generate": generate, "preflight": preflight, "judge": judge}[args.command](args))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
