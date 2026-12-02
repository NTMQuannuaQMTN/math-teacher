"""Diagnose one benchmark question end to end through the solve pipeline, with attempt-level evidence.

Run (from services/api). Without --live NOTHING is called: the plan is printed and the script exits.
  uv run python scripts/diagnose_solve.py --item hcm-2025-thuong/2b              # dry run: plan only
  uv run python scripts/diagnose_solve.py --item hcm-2025-thuong/2b --live --session var/diagnostics/s1.json

Spending: a live run needs a session file. The session holds an allowance (--session-cap-sgd, default SGD 1.50) and
a run limit (--max-runs, default 4) shared by all its runs; a run is registered before its first call, so failed runs
count. Before each run, the session's earlier spend is read from the ledger (charges, and open reservations at their
full amount). During the run app/diagnostics/spend_guard.py refuses any provider request (solve, retry, JSON repair,
examiner, editor, hints, …) that would take the session past its allowance, before anything is reserved or sent.

What runs (identical to the solve worker, app/workers/solve_job.py: build_orchestrator(c).run_solve(...)):
  classify (only when the item has no topic) → formalize → solve / revise loop (escalation, JSON repair, transport
  retries) → deterministic verification in the check sandbox → curriculum → examiner → copy editor (+ examiner
  re-check) → hints. Budget reservation and settlement go through the normal ledger and the configured limits.
What does NOT run: OCR, question review, the API request (auth, rate limits), the solution cache (never consulted on
  this path; the app's own bypass is `force: true` on POST /questions/{id}/solve), the job queue and worker polling,
  persisting a `solutions` row, geometry figure building, and the web UI.

Evidence (app/diagnostics/evidence.py) is written ONLY by this script, to var/diagnostics/<run_id>/ (gitignored, files
0600): evidence.jsonl (spans: diagnostic_run > question > solve_run > solve_attempt > structured_call|examiner >
format_round > provider_call, plus point events) and summary.json. The ledger rows of the run (tagged with a fresh
job_id) are appended at the end. Returned model content is bounded by --max-text-chars; hidden reasoning, prompts,
credentials and headers are never captured.

EXPERIMENT ONLY (--thinking-temperature T): this run's reasoning model samples every round with hidden reasoning ON at
temperature T (ModelSpec.thinking_min_temperature on an in-process copy of the catalogue; config/models.json and
every other process are untouched). Plain calls and JSON-repair rounds keep their own temperatures. T may not be
below the solver's own 0.2 (the setting is a floor). The summary records the requested value, the temperature of
every round the run actually sent, and fingerprints of the input, the catalogue (with and without this setting), the
solve settings and the app code, so that two arms can be shown to differ only in this value.

EXPERIMENT ONLY (--reasoning-effort low|medium|xhigh): this run's reasoning model sends `reasoning_effort` on every
round with hidden reasoning ON (ModelSpec.thinking_reasoning_effort on the same in-process catalogue copy). Without the
option the field is never sent (provider default, "effort unspecified"). The summary's `effort_check` records what each
round sent, whether a reasoning round was rejected (then the run is NOT a valid run of that effort), and whether the
server's reply carried any effort field (names only; otherwise the effective effort is "unknown").

IMPORTANT: this module must stay import-safe. The check sandbox starts processes (forkserver/spawn) that re-import
the main module as "__mp_main__"; any top-level work would run again in every check (the 2026-11-27 defect).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import SecretStr

API_DIR = Path(__file__).resolve().parents[1]
ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "benchmarks" / "authentic" / "exams-2023-2026.jsonl"
SPLITS = ROOT / "benchmarks" / "splits" / "v1.json"
OUT_DIR = API_DIR / "var" / "diagnostics"

# The solve/revise loop's temperature (app/agents/orchestrator.py), the only caller that turns hidden reasoning on.
SOLVE_TEMPERATURE = 0.2
STAGES_INCLUDED = ["classify (only without a topic)", "formalize", "solve/revise loop", "verification (sandbox)",
                   "curriculum", "examiner", "copy editor + re-check", "hints", "budget ledger"]
STAGES_EXCLUDED = ["OCR", "question review", "API request/auth/rate limits", "solution cache (bypassed)",
                   "job queue/worker polling", "solutions-row persistence", "geometry figure building", "web UI"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--item", required=True, help="benchmark id from benchmarks/authentic (dev/validation only)")
    parser.add_argument("--live", action="store_true", help="make the real, metered SoCLaaS calls")
    parser.add_argument("--session", type=Path, help="session file (required with --live): spending cap and run count "
                        "shared by every run of the session; created on first use")
    parser.add_argument("--session-cap-sgd", type=Decimal, default=Decimal("1.50"),
                        help="allowance for a NEW session: every reservation and charge of its runs, failed calls "
                             "included, pending reservations at their full amount")
    parser.add_argument("--max-runs", type=int, default=4, help="run limit for a NEW session (failed runs count)")
    parser.add_argument("--min-start-sgd", type=Decimal, default=Decimal("0.40"),
                        help="do not start a run with less allowance left than this")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--max-text-chars", type=int, default=200_000, help="bound on each captured text")
    parser.add_argument("--thinking-temperature", type=float,
                        help="EXPERIMENT: temperature of every reasoning-ON round of the reasoning model, this run "
                             f"only (>= {SOLVE_TEMPERATURE}); omitted = the catalogue's own setting")
    parser.add_argument("--reasoning-effort", choices=["low", "medium", "xhigh"],
                        help="EXPERIMENT: send reasoning_effort on reasoning-ON rounds of the reasoning model, this "
                             "run only; omitted = the field is not sent")
    return parser.parse_args(argv)


def load_item(item_id: str) -> tuple[dict[str, Any], str | None]:
    """The benchmark item and its split. Test-split items are refused: they must never guide a change."""
    item = next((json.loads(line) for line in BENCH.read_text(encoding="utf-8").splitlines()
                 if line.strip() and json.loads(line)["id"] == item_id), None)
    if item is None:
        raise SystemExit(f"unknown benchmark item: {item_id}")
    split = json.loads(SPLITS.read_text(encoding="utf-8"))["items"].get(item_id) if SPLITS.exists() else None
    if split == "test":
        raise SystemExit(f"{item_id} is in the held-out test split; use a dev or validation item")
    return item, split


def secret_values(settings: Any) -> list[str]:
    """Every configured secret, so the recorder can redact it wherever it might appear."""
    return [v.get_secret_value() for v in vars(settings).values() if isinstance(v, SecretStr) and v.get_secret_value()]


def effective_settings(settings: Any) -> dict[str, Any]:
    """Non-secret settings that shape a solve."""
    keys = ["llm_provider", "soclaas_base_url", "soclaas_timeout_seconds", "soclaas_max_retries", "daily_budget_sgd",
            "restricted_budget_sgd", "warning_budget_sgd", "question_budget_sgd", "solve_max_revisions",
            "solve_critic_enabled", "solve_editor_enabled", "solve_escalate_thinking", "solve_time_budget_seconds",
            "solve_call_timeout_seconds", "solve_geometry_thinking_first", "reasoning_mode", "reservation_ttl_seconds"]
    return {k: str(getattr(settings, k, None)) for k in keys}


def git_state() -> dict[str, Any]:
    def run(*args: str) -> str:
        try:
            return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    return {"branch": run("rev-parse", "--abbrev-ref", "HEAD"), "commit": run("rev-parse", "--short", "HEAD"),
            "uncommitted_files": len([line for line in run("status", "--short").splitlines() if line.strip()])}


def sha256_json(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def tree_sha256(root: Path) -> str:
    """Content hash of every Python file under `root` (paths included): the app code a run executed."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        digest.update(str(path.relative_to(root)).encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def with_thinking_temperature(catalog: Any, value: float | None) -> tuple[Any, dict[str, Any] | None]:
    """EXPERIMENT: a COPY of the catalogue whose reasoning model(s) sample reasoning-ON rounds at `value`. The loaded
    catalogue object and the config file are not modified."""
    if value is None:
        return catalog, None
    if not SOLVE_TEMPERATURE <= value <= 2:
        raise SystemExit(f"--thinking-temperature must be between {SOLVE_TEMPERATURE} and 2 (it is a floor over the "
                         f"solver's {SOLVE_TEMPERATURE})")
    ids = sorted({catalog.for_tier(tier).id for tier in ("reasoning", "geometry_reasoning")})
    before = {m.id: m.thinking_min_temperature for m in catalog.models if m.id in ids}
    models = [m.model_copy(update={"thinking_min_temperature": value}) if m.id in ids else m for m in catalog.models]
    return catalog.model_copy(update={"models": models}), {"requested": value, "models": ids,
                                                            "catalogue_value_replaced": before}


def with_reasoning_effort(catalog: Any, value: str | None) -> tuple[Any, dict[str, Any] | None]:
    """EXPERIMENT: a COPY of the catalogue whose reasoning model(s) send `reasoning_effort=value` on reasoning-ON
    rounds. None leaves the catalogue as it is (the field is then sent only if the catalogue itself sets it)."""
    if value is None:
        return catalog, None
    ids = sorted({catalog.for_tier(tier).id for tier in ("reasoning", "geometry_reasoning")})
    before = {m.id: m.thinking_reasoning_effort for m in catalog.models if m.id in ids}
    models = [m.model_copy(update={"thinking_reasoning_effort": value}) if m.id in ids else m for m in catalog.models]
    return catalog.model_copy(update={"models": models}), {"requested": value, "models": ids,
                                                            "catalogue_value_replaced": before}


EXPERIMENT_FIELDS = ("thinking_min_temperature", "thinking_reasoning_effort")


def config_fingerprint(catalog: Any, settings: dict[str, Any]) -> dict[str, str]:
    dump = catalog.model_dump(mode="json")

    def without(*fields: str) -> dict[str, Any]:
        return {**dump, "models": [{k: v for k, v in m.items() if k not in fields} for m in dump["models"]]}
    return {"catalogue_sha256": sha256_json(dump),
            "catalogue_sha256_without_thinking_temperature": sha256_json(without("thinking_min_temperature")),
            "catalogue_sha256_without_experiment_fields": sha256_json(without(*EXPERIMENT_FIELDS)),
            "settings_sha256": sha256_json(settings), "app_code_sha256": tree_sha256(API_DIR / "app")}


def round_temperatures(path: Path, requested: float | None) -> dict[str, Any]:
    """What the run actually sent, from its evidence: every format_round's thinking flag and temperature, and every
    reasoning-ON round's completion metadata (no content; hidden reasoning is never captured)."""
    starts: dict[str, dict[str, Any]] = {}
    calls: dict[str, dict[str, Any]] = {}
    rounds: list[dict[str, Any]] = []
    if not path.exists():
        return {"rounds": [], "thinking_rounds": [], "thinking_temperatures": [], "matches_request": None}
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record.get("kind") == "structured_call" and record.get("event") == "start":
            calls[record["id"]] = record
        if record.get("kind") != "format_round":
            continue
        if record.get("event") == "start":
            starts[record["id"]] = record
            continue
        start = starts.get(record["id"], {})
        call = calls.get(start.get("parent_id", ""), {})
        content = record.get("returned_content") or {}
        rounds.append({"purpose": call.get("purpose"), "model": call.get("model"), "round": start.get("round"),
                       "is_repair": start.get("is_repair"), "thinking": start.get("thinking"),
                       "temperature": start.get("temperature"), "caller_temperature": call.get("temperature"),
                       "max_tokens": start.get("max_tokens"), "outcome": record.get("outcome"),
                       "reasoning_effort": start.get("reasoning_effort"),
                       "finish_reason": record.get("finish_reason"),
                       "completion_tokens": record.get("completion_tokens"),
                       "prompt_tokens": record.get("prompt_tokens"), "elapsed_ms": record.get("elapsed_ms"),
                       "error_kind": record.get("error_kind"),
                       "answer_chars": content.get("chars_total") if content.get("available") else None,
                       "hit_output_limit": (record.get("completion_tokens") is not None
                                            and record.get("completion_tokens") == start.get("max_tokens")),
                       "charged_sgd": record.get("charged_sgd")})
    thinking = [r for r in rounds if r["thinking"] is True]
    temps = [r["temperature"] for r in thinking]
    return {"rounds": rounds, "thinking_rounds": thinking, "thinking_temperatures": temps,
            "other_round_temperatures": sorted({r["temperature"] for r in rounds if r["thinking"] is not True},
                                               key=lambda t: (t is None, t)),
            "matches_request": None if requested is None or not temps else all(t == requested for t in temps)}


def effort_check(path: Path, requested: str | None) -> dict[str, Any]:
    """What `reasoning_effort` the run actually sent, from its evidence, and whether it was honoured visibly."""
    rounds = round_temperatures(path, None)["rounds"]
    thinking = [r for r in rounds if r["thinking"] is True]
    others = [r for r in rounds if r["thinking"] is not True]
    fields: set[str] = set()
    usage_keys: set[str] = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if record.get("kind") == "provider_call" and record.get("event") == "end":
                fields.update(record.get("response_fields") or [])

                def keys(value: Any, prefix: str = "") -> None:
                    for k, v in (value or {}).items():
                        usage_keys.add(prefix + k)
                        if isinstance(v, dict):
                            keys(v, prefix + k + ".")
                keys(record.get("usage_numbers"))
    rejected = [r for r in thinking if r["outcome"] == "provider_failed" and r["error_kind"] == "bad_request"]
    effort_fields = sorted(f for f in fields | usage_keys if "effort" in f.lower())
    sent = [r["reasoning_effort"] for r in thinking]
    return {"requested": requested, "thinking_rounds_sent": sent,
            "non_thinking_rounds_with_effort": sum(r["reasoning_effort"] is not None for r in others),
            "matches_request": (all(e == requested for e in sent) if sent else None),
            "rejected_rounds": len(rejected), "valid_for_requested_effort": bool(sent) and not rejected
            and all(e == requested for e in sent),
            "response_fields_seen": sorted(fields), "usage_keys_seen": sorted(usage_keys),
            "effective_effort_reported": effort_fields or "unknown"}


def read_session(path: Path, cap: Decimal, max_runs: int) -> dict[str, Any]:
    if path.exists():
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return data
    return {"created_at": datetime.now(UTC).isoformat(timespec="seconds"), "cap_sgd": str(cap), "max_runs": max_runs,
            "runs": []}


def write_private_json(path: Path, data: dict[str, Any]) -> Path:
    """Atomic write, 0600 in a 0700 directory."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, default=str)
    os.replace(tmp, path)
    return path


async def session_spend(c: Any, session: dict[str, Any]) -> dict[str, Any]:
    """What the session's earlier runs cost, from the ledger (the source of truth across processes): every row of
    their job ids at its charge, or at its full reservation while still open."""
    from sqlalchemy import func, select

    from app.models import LlmCall

    job_ids = [uuid.UUID(r["job_id"]) for r in session["runs"]]
    if not job_ids:
        return {"prior_sgd": Decimal(0), "open_reservations": 0, "rows": 0}
    async with c.db.sessionmaker() as db:
        total, open_count, rows = (await db.execute(select(
            func.coalesce(func.sum(func.coalesce(LlmCall.actual_sgd, LlmCall.reserved_sgd)), 0),
            func.count().filter(LlmCall.status == "reserved"), func.count()).where(LlmCall.job_id.in_(job_ids)))).one()
    return {"prior_sgd": Decimal(total), "open_reservations": int(open_count), "rows": int(rows)}


async def diagnose(args: argparse.Namespace) -> tuple[Path, dict[str, Any]]:
    # Imported here, not at module level: keeps `import diagnose_solve` free of app start-up work.
    from sqlalchemy import select

    from app.agents.orchestrator import SolveInput
    from app.config import get_settings
    from app.container import build_container
    from app.diagnostics import evidence, spend_guard
    from app.models import LlmCall
    from app.solvers.schemas import PIPELINE_VERSION
    from app.workers.solve_job import build_orchestrator

    if args.session is None:
        raise SystemExit("--live needs --session: every live run must count against a session allowance")
    item, split = load_item(args.item)
    settings = get_settings()
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}"
    out: Path = args.out_dir / run_id  # the recorder creates it (0700) on its first write
    recorder = evidence.Recorder(out / "evidence.jsonl", run_id, max_text_chars=args.max_text_chars,
                                 secrets=secret_values(settings))
    job_id = uuid.uuid4()  # tags every ledger row of this run (llm_calls.job_id has no foreign key)
    session = read_session(args.session, args.session_cap_sgd, args.max_runs)
    cap, max_runs = Decimal(session["cap_sgd"]), int(session["max_runs"])
    summary: dict[str, Any] = {"run_id": run_id, "item": args.item, "split": split, "job_id": str(job_id),
                               "pipeline_version": PIPELINE_VERSION, "evidence": str(out / "evidence.jsonl"),
                               "session": str(args.session), "session_cap_sgd": str(cap),
                               "input_sha256": sha256_json({"problem_text": item["problem_text"],
                                                            "topic": item.get("topic")})}
    c = build_container(settings)
    override = None
    if c.gateway is not None:
        # Per-run experiment setting: a copy of the catalogue for this process only (never the shared file).
        c.gateway.catalog, override = with_thinking_temperature(c.gateway.catalog, args.thinking_temperature)
        c.gateway.catalog, effort = with_reasoning_effort(c.gateway.catalog, args.reasoning_effort)
        summary.update({"thinking_temperature_override": override, "reasoning_effort_override": effort,
                        "config_fingerprint": config_fingerprint(c.gateway.catalog, effective_settings(settings))})
    started = datetime.now(UTC)
    outcome = None
    rows: list[Any] = []
    try:
        if c.gateway is None:
            raise SystemExit("solver not configured (no SoCLaaS key or model catalogue)")
        prior = await session_spend(c, session)
        remaining = cap - prior["prior_sgd"]
        summary.update({"session_prior_sgd": str(prior["prior_sgd"]), "session_prior_open_reservations":
                        prior["open_reservations"], "session_runs_before": len(session["runs"])})
        if len(session["runs"]) >= max_runs:
            raise SystemExit(f"session run limit reached ({max_runs} runs)")
        if remaining < args.min_start_sgd:
            raise SystemExit(f"session allowance left SGD {remaining} < --min-start-sgd {args.min_start_sgd}")
        # Registered BEFORE any call, so a crashed run still counts (runs and spend).
        session["runs"].append({"run_id": run_id, "job_id": str(job_id), "item": args.item,
                                "thinking_temperature": args.thinking_temperature,
                                "reasoning_effort": args.reasoning_effort,
                                "started_at": started.isoformat(timespec="seconds"), "outcome": "started"})
        write_private_json(args.session, session)
        guard = spend_guard.SpendGuard(cap, prior["prior_sgd"])
        before = await c.budget.status()
        # Keys "<tier>_model": a bare "reasoning" key would be dropped by the recorder's hidden-reasoning filter.
        routing = {f"{tier}_model": c.gateway.catalog.for_tier(tier).id for tier in ("fast", "reasoning")}
        try:
            with spend_guard.guarding(guard), evidence.recording(recorder), evidence.span(
                    "diagnostic_run", item=args.item, split=split, job_id=job_id, pipeline_version=PIPELINE_VERSION,
                    git=git_state(), models=routing, settings=effective_settings(settings),
                    stages_included=STAGES_INCLUDED, stages_excluded=STAGES_EXCLUDED,
                    thinking_temperature_override=override, config_fingerprint=summary.get("config_fingerprint"),
                    reasoning_effort_override=summary.get("reasoning_effort_override"),
                    input_sha256=summary["input_sha256"],
                    session={"cap_sgd": cap, "prior_sgd": prior["prior_sgd"], "remaining_at_start_sgd": remaining},
                    budget_before={"spent_sgd": before.spent_sgd, "reserved_sgd": before.reserved_sgd}) as run_span:
                with evidence.span("question", item=args.item, topic=item.get("topic"),
                                   problem_text=item["problem_text"], reference_answer=item.get("reference_answer"),
                                   answer_status=item.get("answer_status")):
                    outcome = await build_orchestrator(c).run_solve(
                        SolveInput(item["problem_text"], [item["topic"]] if item.get("topic") else [], None, job_id))
                after = await c.budget.status()
                run_span.set(state=outcome.state.value, status=outcome.best.status if outcome.best else None,
                             budget_after={"spent_sgd": after.spent_sgd, "reserved_sgd": after.reserved_sgd},
                             spend_guard=guard.snapshot())
        except Exception as exc:  # recorded, never hidden: the summary says the run did not finish
            summary.update({"run_error": type(exc).__name__, "run_error_code": getattr(exc, "code", None),
                            "run_error_message": str(exc)[:300]})
        finished = datetime.now(UTC)
        async with c.db.sessionmaker() as db:
            rows = list((await db.scalars(select(LlmCall).where(LlmCall.job_id == job_id)
                                          .order_by(LlmCall.created_at))).all())
            # Calls on the ledger during this run that are NOT this run's: would expose stray solves (e.g. a check
            # child re-running this script) or any other spending at the same time.
            foreign = list((await db.scalars(select(LlmCall).where(
                LlmCall.created_at >= started, LlmCall.created_at <= finished,
                (LlmCall.job_id != job_id) | LlmCall.job_id.is_(None)))).all())
        with evidence.recording(recorder):
            evidence.emit("ledger_rows", source="llm_calls (app ledger; failed calls are charged their reservation)",
                          rows=[{"ledger_call_id": r.id, "purpose": r.purpose, "model": r.model, "status": r.status,
                                 "outcome": r.outcome, "reserved_sgd": r.reserved_sgd, "charged_sgd": r.actual_sgd,
                                 "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens,
                                 "latency_ms": r.latency_ms, "created_at": r.created_at, "settled_at": r.settled_at}
                                for r in rows],
                          foreign_calls_during_run=[{"ledger_call_id": r.id, "job_id": r.job_id, "purpose": r.purpose}
                                                    for r in foreign])
        best = outcome.best if outcome is not None else None
        verify_ms = [t["ms"] for t in (outcome.trace if outcome else []) if t.get("state") == "verify"]
        summary.update({
            "elapsed_seconds": round((finished - started).total_seconds(), 1),
            "state": outcome.state.value if outcome else None, "error_code": outcome.error_code if outcome else None,
            "status": best.status if best else None, "attempts": outcome.attempts if outcome else None,
            "cost_sgd_reported": str(outcome.cost_sgd) if outcome else None,
            "ledger_calls": len(rows),
            "ledger_charged_sgd": str(sum((r.actual_sgd or Decimal(0)) for r in rows)),
            "ledger_open_reservations": sum(r.status == "reserved" for r in rows),
            "ledger_open_reserved_sgd": str(sum((r.reserved_sgd for r in rows if r.status == "reserved"),
                                                Decimal(0))),
            "ledger_failed_calls": sum((r.outcome or "").startswith("provider_") for r in rows),
            "foreign_calls_during_run": len(foreign),
            "verify_ms": verify_ms,
            "verification_errors": [e.detail for e in (best.evidence if best else []) if e.outcome == "error"],
            "spend_guard": guard.snapshot(),
            # Whether the returned attempt may be shown as a lesson (app/verification/acceptance.py).
            "acceptance": outcome.acceptance.record() if outcome and outcome.acceptance else None,
            "final_answer": [p.machine_answer.model_dump() for p in best.solution.parts] if best else None,
            "final_answer_latex": [p.final_answer_latex for p in best.solution.parts] if best else None,
            "reference_answer": item.get("reference_answer"),
            "evidence_records": recorder.records_written,
            "evidence_capture_failed": recorder.error,
            "structured_modes": {f"{tier}_model": c.gateway.catalog.for_tier(tier).structured_output
                                 for tier in ("fast", "reasoning")},
        })
        session["runs"][-1].update({"finished_at": finished.isoformat(timespec="seconds"),
                                    "outcome": summary.get("run_error") or summary["state"],
                                    "ledger_sgd": summary["ledger_charged_sgd"],
                                    "open_reserved_sgd": summary["ledger_open_reserved_sgd"]})
        write_private_json(args.session, session)
    finally:
        await c.aclose()
    return out, summary


def write_summary(out: Path, summary: dict[str, Any]) -> Path:
    from app.diagnostics.evidence import failure_counts

    # Failed provider calls by class (backend_conflict vs unrelated provider errors), from the evidence file.
    summary["provider_failures_by_class"] = failure_counts(out / "evidence.jsonl")
    override = summary.get("thinking_temperature_override") or {}
    summary["sent_temperatures"] = round_temperatures(out / "evidence.jsonl", override.get("requested"))
    summary["effort_check"] = effort_check(out / "evidence.jsonl",
                                           (summary.get("reasoning_effort_override") or {}).get("requested"))
    return write_private_json(out / "summary.json", summary)


def exit_code(summary: dict[str, Any]) -> int:
    """2 = the provider rejected the requested reasoning effort: visible, never a silent fallback (the run's later
    plain attempts are NOT a run of that effort). 1 = the run did not finish. 0 = finished."""
    if (summary.get("effort_check") or {}).get("rejected_rounds"):
        return 2
    return 1 if summary.get("run_error") else 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    item, split = load_item(args.item)
    if not args.live:
        print(f"DRY RUN (no calls). Item {args.item} ({split}, topic {item.get('topic')}).\n"
              f"Would run: {', '.join(STAGES_INCLUDED)}.\nNot run: {', '.join(STAGES_EXCLUDED)}.\n"
              f"Evidence would go to {args.out_dir}/<run_id>/. Add --live --session FILE to make the real, "
              "metered calls.")
        return 0
    out, summary = asyncio.run(diagnose(args))
    print(write_summary(out, summary).read_text(encoding="utf-8"))
    code = exit_code(summary)
    if code == 2:
        print(f"REASONING EFFORT REJECTED: {args.reasoning_effort!r} was refused by the provider", file=sys.stderr)
    return code


if __name__ == "__main__":  # REQUIRED: sandbox child processes re-import this file as "__mp_main__"
    sys.exit(main())
