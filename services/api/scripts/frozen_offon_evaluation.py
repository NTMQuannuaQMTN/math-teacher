"""Frozen equality checker: paired examiner comparison, equality notes OFF vs ON (2026-12-01, isolated).

    preflight  OFFLINE. Analyses once per item (the app's bounded entry points), assembles the exact examiner messages
               of both arms, verifies that they differ only by the equality notes, freezes the hashes of the code and
               configuration, and writes the manifest with a seeded, counterbalanced schedule. No provider.
    run        LIVE, only through ../../isolated-live-offon.sh (per-process key injection). Sequential examiner calls
               of the frozen schedule, nothing else.

Spending (one task cap, CAP_SGD): before EVERY provider request (retries and JSON repairs included) the guard requires
    task spend (from the ledger, every row of the task's job ids) + every pending request at its BOUND + the next
    request's BOUND  ≤  CAP_SGD,
where a request's bound is the price of (UTF-8 bytes of all its messages + the schema + margins + a full previous
reply for a repair round) input tokens and its full max_tokens output — a strict upper bound (a token is at least one
byte), unlike the gateway's own reservation, which estimates the input and is exceeded when the estimate is low.
Purpose "critique" only. Every judgement is registered before its first request, so a crash still counts. The examiner
inputs are refused unless (system, user) hash to the frozen ones; frozen code hashes are re-checked before each
repetition and at the end. No reference, label or expected verdict is ever read by this runner or sent.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import random
import sys
import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.critic import CRITIC_SYSTEM, Critique, critic_user, critique_solution
from app.diagnostics.evidence import digest
from app.diagnostics.spend_guard import SessionAllowanceExceeded, SpendGuard
from app.solvers.schemas import ModelSolution
from app.verification import equality_claims, modular_claims

API = Path(__file__).resolve().parents[1]
CAP_SGD = Decimal("1.00")
MAX_INVOCATIONS = 48
ARMS = ("OFF", "ON")
SEED = 20261201
ITEM_FIELDS = {"key", "problem_text", "solution", "solution_digest"}  # nothing else reaches the examiner
FROZEN_FILES = ["app/verification/equality_claims.py", "app/tools/expr.py", "app/verification/modular_claims.py",
                "app/agents/critic.py", "app/verification/acceptance.py", "app/solvers/prompts.py",
                "app/providers/gateway.py", "app/providers/soclaas.py", "app/providers/catalog.py", "app/config.py",
                "app/tools/sandbox.py", "app/billing/budget.py", "config/models.json",
                "scripts/frozen_offon_evaluation.py"]
INPUT_MARGIN_TOKENS = 2000  # chat template, special tokens
NOTES_HEADER = "Ghi chú của công cụ kiểm tra (tính toán chính xác, không phải kết luận chấm):"
REPAIR_MARGIN_TOKENS = 1000  # the repair instruction


def sha256(text: str | bytes) -> str:
    return hashlib.sha256(text.encode("utf-8") if isinstance(text, str) else text).hexdigest()


def frozen_hashes() -> dict[str, str]:
    hashes = {f: sha256((API / f).read_bytes()) for f in FROZEN_FILES}
    hashes["CRITIC_SYSTEM"] = sha256(CRITIC_SYSTEM)
    return hashes


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def arm_equalities(arm: str, analysis: equality_claims.Analysis) -> equality_claims.Analysis:
    """ON: exactly the frozen checker's analysis. OFF: an empty, COMPLETE analysis, so `critique_solution` adds no
    equality note and does not compute one itself."""
    return analysis if arm == "ON" else equality_claims.Analysis()


def notes_for(arm: str, claims: modular_claims.Analysis, analysis: equality_claims.Analysis) -> list[str]:
    """What `critique_solution` assembles: modular notes, then the equality notes of the arm."""
    return modular_claims.examiner_notes(claims) + equality_claims.examiner_notes(arm_equalities(arm, analysis))


def schedule(keys: list[str], seed: int = SEED) -> list[dict[str, Any]]:
    """Two repetitions. Each repetition runs every item once in a random order, its OFF and ON adjacent; which arm goes
    first is balanced across items in repetition 1 and flipped for every item in repetition 2."""
    rng = random.Random(seed)
    first = {}
    order1 = rng.sample(keys, len(keys))
    starts = ["OFF", "ON"] * (len(keys) // 2 + 1)
    rng.shuffle(starts)
    for key, arm in zip(order1, starts, strict=False):
        first[key] = arm
    order2 = rng.sample(keys, len(keys))
    plan, seq = [], 0
    for rep, order in ((1, order1), (2, order2)):
        for key in order:
            arms = (first[key], "ON" if first[key] == "OFF" else "OFF")
            if rep == 2:
                arms = arms[::-1]
            for arm in arms:
                seq += 1
                plan.append({"seq": seq, "rep": rep, "item": key, "arm": arm})
    return plan


async def analyse(items: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    analyses: dict[str, Any] = {}
    records: dict[str, Any] = {}
    for key, item in items.items():
        solution = ModelSolution.model_validate(item["solution"])
        assert digest(solution) == item["solution_digest"], key
        claims = await modular_claims.analyse_bounded(solution)
        equalities = await equality_claims.analyse_bounded(item["problem_text"], solution)
        user = {arm: critic_user(item["problem_text"], solution, notes_for(arm, claims, equalities)) for arm in ARMS}
        analyses[key] = (solution, claims, equalities)
        records[key] = {
            "solution_digest": item["solution_digest"], "equality_status": equalities.status,
            "modular_status": claims.status, "equality_notes": equality_claims.examiner_notes(equalities),
            "modular_notes": modular_claims.examiner_notes(claims), "modular_defects": modular_claims.defects(claims),
            "user_sha256": {arm: sha256(text) for arm, text in user.items()}, "system_sha256": sha256(CRITIC_SYSTEM),
            "identical_arms": user["OFF"] == user["ON"], "_user": user}
    return analyses, records


def verify_inputs(records: dict[str, Any]) -> list[str]:
    """Every reason not to start: the only OFF/ON difference must be the equality notes."""
    problems = []
    for key, r in records.items():
        off, on, notes = r["_user"]["OFF"], r["_user"]["ON"], r["equality_notes"]
        if any(note in off for note in notes):
            problems.append(f"{key}: an equality note is in the OFF input")
        if not all(note in on for note in notes):
            problems.append(f"{key}: an equality note is missing from the ON input")
        if not notes and off != on:
            problems.append(f"{key}: no equality note but the inputs differ")
        if notes:  # a line diff: OFF loses nothing; ON adds only the note lines (and the notes header if OFF had none)
            import difflib
            diff = list(difflib.ndiff(off.split("\n"), on.split("\n")))
            removed = [d[2:] for d in diff if d.startswith("- ")]
            added = [d[2:] for d in diff if d.startswith("+ ")]
            allowed = {f"- {n}" for n in notes} | {"", NOTES_HEADER}
            if removed or not set(added) <= allowed or sorted(a for a in added if a.startswith("- ")) != \
                    sorted(f"- {n}" for n in notes):
                problems.append(f"{key}: the inputs differ by more than the equality notes")
    return problems


async def preflight(args: argparse.Namespace) -> int:
    raw = args.items.read_text(encoding="utf-8")
    items = {it["key"]: it for it in json.loads(raw)["items"]}
    if any(set(it) != ITEM_FIELDS for it in items.values()):
        print("REFUSED: an item carries fields other than the examiner inputs", file=sys.stderr)
        return 3
    _, records = await analyse(items)
    problems = verify_inputs(records)
    plan = schedule(sorted(items))
    if len(plan) > MAX_INVOCATIONS:
        problems.append("more invocations than allowed")
    for r in records.values():
        r["user_preview_lines"] = r["_user"]["ON"].count("\n") + 1
    # pricing must be established offline, or nothing may be spent
    from app.config import get_settings
    from app.providers.catalog import ModelCatalog, cost_sgd
    settings = get_settings()
    catalog = ModelCatalog.load(API / "config" / "models.json") if hasattr(ModelCatalog, "load") else None
    pricing: dict[str, Any] = {}
    try:
        spec = catalog.for_tier("reasoning") if catalog else None
        if spec is None or spec.pricing is None or settings.fx_usd_to_sgd is None:
            raise ValueError("no pricing or exchange rate")
        largest = max(len(r["_user"]["ON"].encode()) for r in records.values()) + len(CRITIC_SYSTEM.encode())
        bound_tokens = largest + len(json.dumps(Critique.model_json_schema()).encode()) + INPUT_MARGIN_TOKENS + \
            4000 + REPAIR_MARGIN_TOKENS
        pricing = {"model": spec.id, "currency": spec.pricing.currency,
                   "input_per_mtok": str(spec.pricing.input_per_mtok),
                   "output_per_mtok": str(spec.pricing.output_per_mtok), "fx_usd_to_sgd": str(settings.fx_usd_to_sgd),
                   "largest_request_bound_sgd": str(cost_sgd(spec, bound_tokens, 4000, settings.fx_usd_to_sgd)),
                   "worst_case_requests_per_invocation": 4}
    except Exception as exc:  # recorded as a preflight problem
        problems.append(f"pricing not established: {type(exc).__name__}: {exc}")
    manifest = {"created_at": now(), "items_sha256": sha256(raw), "cap_sgd": str(CAP_SGD), "pricing": pricing,
                "max_invocations": MAX_INVOCATIONS, "seed": SEED, "frozen": frozen_hashes(),
                "inputs": {k: {kk: vv for kk, vv in r.items() if kk != "_user"} for k, r in records.items()},
                "schedule": plan, "preflight_problems": problems}
    args.out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    for key, r in sorted(records.items()):
        diff = "identical" if r["identical_arms"] else f"+{len(r['equality_notes'])} equality notes"
        print(f"{key}: OFF {r['user_sha256']['OFF'][:12]} ON {r['user_sha256']['ON'][:12]} ({diff})")
    print("preflight problems:", problems or "none")
    return 0 if not problems else 3


# --- live run ---------------------------------------------------------------------------------------------------------

class BoundedCapGuard(SpendGuard):
    """Refuses a request unless task spend + pending bounds + this request's bound stays within the cap."""

    def __init__(self, cap: Decimal, prior: Decimal) -> None:
        super().__init__(cap, prior)
        self.bound = Decimal(0)  # set by the gateway wrapper before each examiner invocation
        self._next = Decimal(0)
        self.log: list[dict[str, str]] = []

    def before_reserve(self, amount: Decimal, *, purpose: str, model: str) -> None:
        bound = max(Decimal(amount), self.bound)
        total = self.committed_and_pending()
        why = "purpose not allowed" if purpose != "critique" else \
            "cap" if total + bound > self.cap else None
        self.log.append({"purpose": purpose, "reservation_sgd": str(amount), "bound_sgd": str(bound),
                         "task_total_before_sgd": str(total), "decision": why or "allowed"})
        if why:
            self.refused.append({"purpose": purpose, "model": model, "bound_sgd": str(bound), "why": why})
            raise SessionAllowanceExceeded(details={"purpose": purpose, "why": why})
        self.requests += 1
        self._next = bound

    def reserved(self, reservation_id: uuid.UUID, amount: Decimal) -> None:
        self.pending[reservation_id] = max(Decimal(amount), self._next)  # pending at its BOUND until settled


class VerifyingGateway:
    """Pass-through that sets the request bound and refuses any examiner input other than the frozen one."""

    def __init__(self, inner: Any, guard: BoundedCapGuard, spec: Any, fx: Decimal) -> None:
        self.inner, self.guard, self.spec, self.fx = inner, guard, spec, fx
        self.expected: tuple[str, str] | None = None
        self.sent: list[dict[str, Any]] = []
        self.schema_bytes = len(json.dumps(Critique.model_json_schema()).encode())

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def request_bound(self, messages: list[Any], max_tokens: int) -> Decimal:
        from app.providers.catalog import cost_sgd

        message_bytes = sum(len(str(m.content).encode()) for m in messages)
        input_tokens = message_bytes + self.schema_bytes + INPUT_MARGIN_TOKENS + max_tokens + REPAIR_MARGIN_TOKENS
        return Decimal(cost_sgd(self.spec, input_tokens, max_tokens, self.fx))

    async def structured(self, **kwargs: Any) -> Any:
        messages = kwargs["messages"]
        record = {"system_sha256": sha256(messages[0].content), "user_sha256": sha256(messages[-1].content),
                  "parameters": {k: kwargs.get(k) for k in ("tier", "schema_name", "max_tokens", "temperature",
                                                            "thinking", "timeout_seconds", "max_retries")}}
        self.sent.append(record)
        if self.expected is None or (record["system_sha256"], record["user_sha256"]) != self.expected:
            record["refused"] = "not the frozen examiner input"
            raise RuntimeError("examiner input differs from the frozen one; not sent")
        self.guard.bound = self.request_bound(messages, kwargs.get("max_tokens") or 4000)
        record["bound_sgd"] = str(self.guard.bound)
        return await self.inner.structured(**kwargs)


async def run(args: argparse.Namespace) -> int:
    from app.config import get_settings
    from app.container import build_container
    from app.diagnostics import evidence
    from app.diagnostics.spend_guard import guarding
    from app.providers.gateway import CallContext
    from scripts.diagnose_solve import secret_values
    from scripts.examiner_live_validation import preflight as isolation_preflight
    from scripts.fresh_algebra_evaluation import ledger_rows, returned_rounds, session_usage

    raw = args.items.read_text(encoding="utf-8")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if sha256(raw) != manifest["items_sha256"] or manifest["preflight_problems"] or \
            Decimal(manifest["cap_sgd"]) != CAP_SGD or len(manifest["schedule"]) > MAX_INVOCATIONS:
        print("REFUSED: items, preflight or limits are not the frozen ones", file=sys.stderr)
        return 3
    if frozen_hashes() != manifest["frozen"]:
        print("REFUSED: frozen code or configuration changed", file=sys.stderr)
        return 3
    settings = get_settings()
    problems = isolation_preflight(settings)
    if problems:
        print("REFUSED (isolation): " + "; ".join(problems), file=sys.stderr)
        return 3
    items = {it["key"]: it for it in json.loads(raw)["items"]}
    analyses, records = await analyse(items)
    changed = [k for k in items if {a: records[k]["user_sha256"][a] for a in ARMS} !=
               manifest["inputs"][k]["user_sha256"]]
    if changed:
        print(f"REFUSED: examiner inputs differ from the frozen ones: {changed}", file=sys.stderr)
        return 3
    session_path = args.out.with_name("session.json")
    session: dict[str, Any] = json.loads(session_path.read_text()) if session_path.exists() else {
        "task": "frozen OFF/ON examiner comparison", "cap_sgd": str(CAP_SGD), "created_at": now(), "judgments": [],
        "generation_runs": []}
    report: dict[str, Any] = {"started_at": now(), "cap_sgd": str(CAP_SGD), "manifest_sha256":
                              sha256(args.manifest.read_bytes()), "judgements": []}

    def save() -> None:
        session_path.write_text(json.dumps(session, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp = args.out.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        tmp.replace(args.out)

    container = build_container(settings)
    try:
        assert container.gateway is not None
        spec = container.gateway.catalog.for_tier("reasoning")
        if spec.pricing is None or settings.fx_usd_to_sgd is None:  # no charge bound: nothing may be spent
            print("REFUSED: pricing or exchange rate not established", file=sys.stderr)
            return 3
        report["model"] = spec.id
        report["pricing"] = {"input_per_mtok": str(spec.pricing.input_per_mtok),
                             "output_per_mtok": str(spec.pricing.output_per_mtok),
                             "currency": spec.pricing.currency, "fx_usd_to_sgd": str(settings.fx_usd_to_sgd)}
        usage = await session_usage(container, session)
        if usage["open_reservations"]:
            print("REFUSED: open reservations in the task session", file=sys.stderr)
            return 3
        report["session_before"] = {k: str(v) for k, v in usage.items()}
        done = {(j["item"], j["arm"], j["rep"]) for j in session["judgments"]}
        stopped: str | None = None
        current_rep = 0
        for entry in manifest["schedule"]:
            key, arm, rep = entry["item"], entry["arm"], entry["rep"]
            if rep != current_rep:  # frozen hashes re-checked before each repetition
                current_rep = rep
                if frozen_hashes() != manifest["frozen"]:
                    stopped = "frozen code or configuration changed"
            row: dict[str, Any] = {**entry, "solution_digest": items[key]["solution_digest"],
                                   "user_sha256": records[key]["user_sha256"][arm],
                                   "identical_arms": records[key]["identical_arms"]}
            if (key, arm, rep) in done:
                row["examiner"] = "not_run (already registered in an earlier process: never rerun)"
                report["judgements"].append(row)
                continue
            if stopped:
                row["examiner"] = f"not_run ({stopped})"
                report["judgements"].append(row)
                continue
            usage = await session_usage(container, session)
            guard = BoundedCapGuard(CAP_SGD, usage["spent_or_reserved_sgd"])
            gateway = VerifyingGateway(container.gateway, guard, spec, Decimal(settings.fx_usd_to_sgd))
            gateway.expected = (sha256(CRITIC_SYSTEM), records[key]["user_sha256"][arm])
            job_id = uuid.uuid4()
            session["judgments"].append({**entry, "job_id": str(job_id), "started_at": now()})
            save()  # registered BEFORE its first request
            solution, claims, equalities = analyses[key]
            run_id = f"{entry['seq']:02d}-{key.replace(':', '_')}-{arm}{rep}"
            evidence_path = args.out.parent / "evidence" / run_id / "evidence.jsonl"
            recorder = evidence.Recorder(evidence_path, run_id, secrets=secret_values(settings))
            started, result, error = time.monotonic(), None, None
            try:
                with guarding(guard), evidence.recording(recorder), evidence.span("examiner_offon", item=key,
                                                                                  arm=arm, rep=rep):
                    result = await critique_solution(gateway, CallContext("critique", None, job_id),  # type: ignore[arg-type]
                                                     items[key]["problem_text"], solution, claims=claims,
                                                     equalities=arm_equalities(arm, equalities))
            except Exception as exc:  # recorded; the run stops
                error = f"{type(exc).__name__}: {str(exc)[:200]}"
                stopped = "runner error"
            row.update(job_id=str(job_id), seconds=round(time.monotonic() - started, 1), sent=gateway.sent,
                       guard={**guard.snapshot(), "log": guard.log}, ledger_rows=await ledger_rows(container, job_id),
                       returned_rounds=[{k: v for k, v in r.items() if k != "returned_content"} | {
                           "returned_chars": (r.get("returned_content") or {}).get("chars_total")}
                           for r in returned_rounds(evidence_path)])
            if result is None:
                row["examiner"] = error or "unavailable"
                if guard.refused:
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
        report["frozen_at_end_unchanged"] = frozen_hashes() == manifest["frozen"]
        report["session_after"] = {k: str(v) for k, v in (await session_usage(container, session)).items()}
        report["finished_at"] = now()
    finally:
        await container.aclose()
        save()
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    pre = sub.add_parser("preflight")
    pre.add_argument("--items", type=Path, required=True)
    pre.add_argument("--out", type=Path, required=True)
    live = sub.add_parser("run")
    live.add_argument("--items", type=Path, required=True)
    live.add_argument("--manifest", type=Path, required=True)
    live.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    return asyncio.run(preflight(args) if args.command == "preflight" else run(args))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
