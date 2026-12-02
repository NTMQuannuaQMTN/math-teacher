"""Judging-only equality-notes OFF/ON on SAVED outputs (2026-12-02, isolated development copy only). No generation.

    freeze     OFFLINE. Hashes of the candidate, parser, examiner/rubric A, solver configuration, gateway, billing
               controls, the runners and the selected inputs; the effective configuration and pricing. No provider.
    preflight  OFFLINE. Assembles both arms' examiner messages for the 7-lesson panel, verifies that the equality
               notes are the only difference (byte-identical controls H3, G5), that G8's ON notes keep its four
               failed-link findings and its separately verified true endpoint statements, that nothing is truncated,
               and records hashes, notes, endpoint statuses, request bounds and the seeded schedule (at most 28).
    judge      LIVE (only through ../../isolated-live-savedjudge.sh). The frozen schedule's examiner calls only.

Spending: ONE task cap, SGD 0.40, over this task's own session (`session.json`, ledger rows of its job ids; never
reset on resume). Before EVERY provider request (retries and repairs included) the guard of
scripts/freshcc_evaluation.py (`TaskGuard`, `BoundGateway`: strict byte-based request bounds, pending requests at their
bound) requires
spend + pending bounds + next bound <= 0.40. Purpose "critique" only: no solver, revision, editor, OCR, hint or tutoring
call can be made. No pricing or exchange rate: nothing is sent. This runner never reads references or assessments.
"""

from __future__ import annotations

import argparse
import asyncio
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
from scripts.freshcc_evaluation import (
    EXPECTED_CHECKER_SHA256,
    JUDGE_PURPOSES,
    RUBRIC_A_SHA256,
    BoundGateway,
    TaskGuard,
    cap_refused,
    effective_config,
    request_bound,
    sha256,
    tree_hash,
)

API = Path(__file__).resolve().parents[1]
ISO = API.parents[1]
CAP_SGD = Decimal("0.40")
MAX_INVOCATIONS = 28
SEED = 202612021
PANEL = ["G5", "G8", "H1", "H3", "H4", "H6", "H7"]
IDENTICAL_CONTROLS = {"H3", "G5"}
G8_TRUE_ENDPOINTS = ["Hai đầu chuỗi $2022+b^2 = (a+b)(b+c)$ được đánh giá riêng: ĐÚNG",
                     "Hai đầu chuỗi $2022+c^2 = (c+a)(b+c)$ được đánh giá riêng: ĐÚNG"]
G8_FAILED_LINKS = ["$ab+bc+ca+b^2 = b(a+b) + c(b+c)$", "$b(a+b) + c(b+c) = (a+b)(b+c).$",
                   "$ab+bc+ca+c^2 = a(c+a) + b(b+c)$", "$a(c+a) + b(b+c) = (c+a)(b+c).$"]
ITEM_FIELDS = {"key", "problem_text", "solution", "solution_digest"}  # nothing else reaches the examiner
KEY_FILES = ["app/verification/equality_claims.py", "app/tools/expr.py", "app/verification/modular_claims.py",
             "app/agents/critic.py", "app/verification/acceptance.py", "app/solvers/prompts.py",
             "app/solvers/schemas.py", "app/agents/orchestrator.py", "app/providers/gateway.py",
             "app/providers/soclaas.py", "app/providers/catalog.py", "app/config.py", "app/tools/sandbox.py",
             "app/billing/budget.py", "app/diagnostics/spend_guard.py", "config/models.json",
             "scripts/savedjudge_evaluation.py", "scripts/freshcc_evaluation.py", "scripts/frozen_offon_evaluation.py",
             "scripts/fresh_algebra_evaluation.py", "scripts/examiner_live_validation.py"]


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def frozen_hashes() -> dict[str, str]:
    hashes = {f: sha256((API / f).read_bytes()) for f in KEY_FILES}
    hashes["app/** (tree)"] = tree_hash(API / "app", "*.py")
    hashes["config/** (tree)"] = tree_hash(API / "config", "*")
    hashes["CRITIC_SYSTEM"] = sha256(CRITIC_SYSTEM)
    for f in ("isolated.sh", "isolated-live-savedjudge.sh"):
        hashes[f] = sha256((ISO / f).read_bytes())
    return hashes


def freeze(args: argparse.Namespace) -> int:
    from app.config import get_settings

    settings = get_settings()
    problems = []
    if sha256((API / KEY_FILES[0]).read_bytes()) != EXPECTED_CHECKER_SHA256:
        problems.append("equality checker is not the candidate 2ac42310…")
    if sha256(CRITIC_SYSTEM) != RUBRIC_A_SHA256:
        problems.append("rubric A differs")
    config = effective_config(settings)
    if config["tiers"]["reasoning"]["pricing"] is None or settings.fx_usd_to_sgd is None:
        problems.append("no pricing or exchange rate")
    record = {"frozen_at": now(), "frozen": frozen_hashes(), "config": config,
              "inputs_sha256": {str(p): sha256(p.read_bytes()) for p in args.inputs},
              "cap_sgd": str(CAP_SGD), "max_invocations": MAX_INVOCATIONS, "seed": SEED, "panel": PANEL,
              "problems": problems}
    args.out.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    print("freeze problems:", problems or "none")
    return 0 if not problems else 3


def check_frozen(path: Path) -> dict[str, Any]:
    from app.config import get_settings

    record: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if record["problems"] or frozen_hashes() != record["frozen"]:
        raise SystemExit("REFUSED: frozen code, configuration or wrapper changed since `freeze`")
    if effective_config(get_settings()) != record["config"]:
        raise SystemExit("REFUSED: the effective configuration differs from the frozen one")
    for p, digest_ in record["inputs_sha256"].items():
        if sha256(Path(p).read_bytes()) != digest_:
            raise SystemExit(f"REFUSED: frozen input changed: {p}")
    return record


def g8_checks(notes: list[str]) -> list[str]:
    """G8's ON notes must keep all four failed-link findings and both separately verified TRUE endpoint statements."""
    problems = []
    if len(notes) != 4:
        problems.append(f"G8: {len(notes)} ON notes, expected 4")
    for link in G8_FAILED_LINKS:
        if not any(n.split(" không đúng")[0].endswith(link) for n in notes):
            problems.append(f"G8: failed-link finding missing: {link}")
    for statement in G8_TRUE_ENDPOINTS:
        if not any(statement in n for n in notes):
            problems.append(f"G8: true endpoint statement missing: {statement}")
    return problems


async def preflight(args: argparse.Namespace) -> int:
    from app.config import get_settings
    from app.providers.catalog import ModelCatalog
    from scripts.frozen_offon_evaluation import analyse, schedule, verify_inputs

    check_frozen(args.frozen)
    raw = args.lessons.read_text(encoding="utf-8")
    items = {it["key"]: it for it in json.loads(raw)["items"]}
    problems: list[str] = []
    if sorted(items) != sorted(PANEL) or any(set(it) != ITEM_FIELDS for it in items.values()):
        problems.append("the lessons are not exactly the declared panel, or carry fields other than examiner inputs")
    analyses, records = await analyse(items)
    problems += verify_inputs(records)
    for key in IDENTICAL_CONTROLS:
        if records[key]["equality_notes"] or not records[key]["identical_arms"]:
            problems.append(f"{key}: a control must have no equality note and identical messages")
    problems += g8_checks(records["G8"]["equality_notes"])
    settings = get_settings()
    spec = ModelCatalog.load(API / "config" / "models.json").for_tier("reasoning")
    schema_bytes = len(json.dumps(Critique.model_json_schema()).encode())
    inputs = {}
    for key, r in records.items():
        _, _, equalities = analyses[key]
        if equalities.status != "complete" or equalities.endpoint_status not in ("", "complete"):
            problems.append(f"{key}: equality analysis {equalities.status}/{equalities.endpoint_status}")
        user_bytes = {arm: len(r["_user"][arm].encode()) for arm in ("OFF", "ON")}
        if any(note not in r["_user"]["ON"] for note in r["equality_notes"]):
            problems.append(f"{key}: a note is truncated or missing in the ON input")
        bound = request_bound(spec, Decimal(str(settings.fx_usd_to_sgd)),
                              [SimpleNamespace(content=CRITIC_SYSTEM), SimpleNamespace(content=r["_user"]["ON"])],
                              schema_bytes, 4000, False)
        if user_bytes["ON"] + len(CRITIC_SYSTEM.encode()) + schema_bytes + 4000 > spec.context_window:
            problems.append(f"{key}: the ON input may not fit the context window")
        endpoint_rows = []
        for c in equalities.checks:
            if c.reportable:
                chain = c.chain or {}
                endpoint_rows.append({"step": c.step, "claim": c.claim, "chain_id": chain.get("id"),
                                      "link": chain.get("link"), "links": chain.get("links"),
                                      "endpoints": chain.get("endpoints")})
        inputs[key] = {**{k: v for k, v in r.items() if k != "_user"}, "user_bytes": user_bytes,
                       "note_chars": [len(n) for n in r["equality_notes"]], "endpoint_rows": endpoint_rows,
                       "request_bound_sgd_on": str(bound[0])}
    plan = schedule(sorted(items), SEED)
    if len(plan) > MAX_INVOCATIONS:
        problems.append("more invocations than allowed")
    manifest = {"created_at": now(), "lessons_sha256": sha256(raw), "frozen_sha256": sha256(args.frozen.read_bytes()),
                "cap_sgd": str(CAP_SGD), "max_invocations": MAX_INVOCATIONS, "seed": SEED, "inputs": inputs,
                "schedule": plan, "preflight_problems": problems}
    args.out.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    for key, r in sorted(inputs.items()):
        diff = "identical (variability control)" if r["identical_arms"] else f"+{len(r['equality_notes'])} notes"
        print(f"{key}: OFF {r['user_sha256']['OFF'][:12]} ON {r['user_sha256']['ON'][:12]} {diff} bytes "
              f"{r['user_bytes']} bound {r['request_bound_sgd_on']}")
    print("preflight problems:", problems or "none")
    return 0 if not problems else 3


def read_session(path: Path) -> dict[str, Any]:
    if path.exists():
        session: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        if session.get("cap_sgd") != str(CAP_SGD):
            raise SystemExit("REFUSED: the session file's cap is not the frozen one")
        return session
    return {"task": "saved-output judging OFF/ON", "created_at": now(), "cap_sgd": str(CAP_SGD),
            "generation_runs": [], "judgments": []}


async def judge(args: argparse.Namespace) -> int:
    from app.config import get_settings
    from app.container import build_container
    from app.diagnostics import evidence
    from app.diagnostics.spend_guard import guarding
    from app.providers.gateway import CallContext
    from scripts.diagnose_solve import secret_values
    from scripts.examiner_live_validation import preflight as isolation_preflight
    from scripts.fresh_algebra_evaluation import ledger_rows, returned_rounds, session_usage
    from scripts.frozen_offon_evaluation import analyse, arm_equalities

    check_frozen(args.frozen)
    raw = args.lessons.read_text(encoding="utf-8")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if sha256(raw) != manifest["lessons_sha256"] or manifest["preflight_problems"] or \
            manifest["frozen_sha256"] != sha256(args.frozen.read_bytes()) or \
            len(manifest["schedule"]) > MAX_INVOCATIONS or manifest["cap_sgd"] != str(CAP_SGD):
        raise SystemExit("REFUSED: lessons, preflight, frozen record or limits are not the frozen ones")
    settings = get_settings()
    trouble = isolation_preflight(settings)
    if trouble:
        raise SystemExit("REFUSED (isolation): " + "; ".join(trouble))
    if settings.fx_usd_to_sgd is None:
        raise SystemExit("REFUSED: no exchange rate")
    items = {it["key"]: it for it in json.loads(raw)["items"]}
    analyses, records = await analyse(items)
    if any({a: records[k]["user_sha256"][a] for a in ("OFF", "ON")} != manifest["inputs"][k]["user_sha256"]
           for k in items):
        raise SystemExit("REFUSED: examiner inputs differ from the frozen ones")
    session = read_session(args.session)
    report: dict[str, Any] = {"started_at": now(), "manifest_sha256": sha256(args.manifest.read_bytes()),
                              "judgements": []}

    def save() -> None:
        tmp = args.session.with_suffix(".tmp")
        tmp.write_text(json.dumps(session, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(args.session)
        out = args.out.with_suffix(".tmp")
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        out.replace(args.out)

    container = build_container(settings)
    try:
        assert container.gateway is not None
        fx = Decimal(settings.fx_usd_to_sgd)
        before = await session_usage(container, session)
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
                row["examiner"] = "not_run (" + (stopped or "already registered: never rerun") + ")"
                report["judgements"].append(row)
                continue
            usage = await session_usage(container, session)
            guard = TaskGuard({"total": (CAP_SGD, usage["spent_or_reserved_sgd"])}, JUDGE_PURPOSES)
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
                with guarding(guard), evidence.recording(recorder), evidence.span("examiner_savedjudge", item=key,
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
        report["session_after"] = {k: str(v) for k, v in (await session_usage(container, session)).items()}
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
    pre = sub.add_parser("preflight")
    live = sub.add_parser("judge")
    for p in (pre, live):
        p.add_argument("--frozen", type=Path, required=True)
        p.add_argument("--lessons", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
    live.add_argument("--manifest", type=Path, required=True)
    live.add_argument("--session", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "freeze":
        return freeze(args)
    return asyncio.run(preflight(args) if args.command == "preflight" else judge(args))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
