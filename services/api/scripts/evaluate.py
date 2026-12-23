"""Resumable evaluation of the solve pipeline on a frozen split, with metrics against reference answers.

Run (from services/api; real SoCLaaS calls, metered by the budget ledger like the app):
  uv run python scripts/evaluate.py --run baseline-v1 --split dev --only-expected --per-topic 10
  uv run python scripts/evaluate.py --run baseline-v1 --report        # metrics only, no model calls

- Split from benchmarks/splits/v1.json (scripts/make_splits.py). The TEST split is refused unless --final-test is
  given: it is for final comparisons only and must never guide a change.
- Resumable: results append to benchmarks/results/eval-<run>.jsonl as each problem finishes; a restart skips the
  problems already there. The item list of a run is frozen in benchmarks/results/eval-<run>.items.json at its first
  start, so a resumed run evaluates exactly the same problems.
- Budget guard: before each problem the day's spend (spent + reserved, from the ledger) is read; at --stop-at-sgd no
  new problem starts. The settings' daily ceiling and per-question cap apply on top.

Metrics (computed from the results file, never estimated):
- answer accuracy on items with a machine-checkable reference answer (scripts/run_benchmark.answer_matches);
- status mix (VERIFIED / PARTIALLY_VERIFIED / UNVERIFIED / INCORRECT / UNSOLVED);
- verifier false acceptance: VERIFIED (or PARTIALLY_VERIFIED) with a wrong answer; false rejection: INCORRECT with a
  right answer; "uncertain when wrong": wrong answers not labelled VERIFIED/PARTIALLY_VERIFIED;
- curriculum compliance; examiner verdicts; editor activity; latency mean/p95; cost per problem and per correct answer.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import preview_gate
from run_benchmark import answer_matches

from app.agents.orchestrator import SolveInput, SolveOutcome
from app.config import get_settings
from app.container import Container, build_container
from app.solvers import release_gate
from app.solvers.schemas import PIPELINE_VERSION
from app.verification import acceptance, trust
from app.workers.solve_job import build_orchestrator, stored_solution

ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "benchmarks" / "authentic" / "exams-2023-2026.jsonl"
SPLITS = ROOT / "benchmarks" / "splits" / "v1.json"
# Test items seen during development (the split file itself is never rewritten): left out of held-out runs.
EXPOSURES = ROOT / "benchmarks" / "splits" / "v1-exposures.json"
RESULTS = ROOT / "benchmarks" / "results"
TOPICS = ("algebra", "geometry", "number_theory", "combinatorics")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def exposed_items(path: Path = EXPOSURES) -> set[str]:
    if not path.exists():
        return set()
    return {e["item"] for e in json.loads(path.read_text(encoding="utf-8"))["exposures"]}


def select(args: argparse.Namespace) -> list[str]:
    split = json.loads(SPLITS.read_text(encoding="utf-8"))
    items = read_jsonl(BENCH)
    chosen = [i for i in items if split["items"].get(i["id"]) == args.split]
    if args.split == "test":
        exposed = exposed_items()
        left_out = sorted(i["id"] for i in chosen if i["id"] in exposed)
        if left_out:
            print(f"left out of the held-out run (exposed during development, {EXPOSURES.name}): "
                  f"{', '.join(left_out)}", flush=True)
        chosen = [i for i in chosen if i["id"] not in exposed]
    if args.only_expected:
        chosen = [i for i in chosen if i.get("expected")]
    if args.per_topic:
        per: dict[str, int] = defaultdict(int)
        kept = []
        for item in chosen:
            topic = item.get("topic") or "other"
            if per[topic] < args.per_topic:
                per[topic] += 1
                kept.append(item)
        chosen = kept
    return [i["id"] for i in chosen]


def presentation(outcome: SolveOutcome) -> dict[str, Any]:
    """What a student would get from this outcome: the trust label (verification.trust; benchmark texts are typed,
    so there is no OCR doubt) and, for a shown lesson, its parts exactly as the API would serve them."""
    if outcome.best is None:
        return {"trust": "none", "trust_reasons": [], "parts": None}
    result, status, curriculum, _ = stored_solution(outcome)
    view = acceptance.presented(result, status, curriculum)
    label = trust.assess(view, ocr_doubt=False, stale=False)
    parts = None
    if view.trusted:
        parts = [{"label": p["label"], "answer_kind": p["answer_kind"], "final_answer_latex": p["final_answer_latex"],
                  "steps": p["steps"]} for p in (view.result.get("solution") or {}).get("parts", [])]
    return {"trust": label.level, "trust_reasons": list(label.reasons), "parts": parts}


def run_context(c: Container) -> dict[str, Any]:
    """The solving code, settings and models a run measures (release_gate). A resumed run must match it."""
    assert c.gateway is not None
    return {"fingerprint": release_gate.fingerprint(), "pipeline_version": PIPELINE_VERSION,
            "settings": release_gate.solve_settings(c.settings), "models": release_gate.solve_models(c.gateway.catalog)}


def record(item: dict[str, Any], outcome: SolveOutcome, seconds: float) -> dict[str, Any]:
    best = outcome.best
    solution = best.solution if best else None
    expected = item.get("expected")
    edit = next((t for t in outcome.trace if t.get("state") == "edit"), {})
    return {
        **presentation(outcome),
        "id": item["id"], "topic": item.get("topic"), "has_reference": bool(expected),
        "correct": answer_matches(expected, solution) if expected else None,
        "status": best.status if best else None, "solved": bool(solution and solution.solved),
        "curriculum": best.curriculum.status if best and best.curriculum else None,
        "examiner": best.critique.verdict if best and best.critique else None,
        "examiner_blocking": len(best.critique.blocking) if best and best.critique else None,
        # Whether students would see it (app/verification/acceptance.py); `correct` judges the generated maths.
        "acceptance": outcome.acceptance.reason if outcome.acceptance else None,
        "defects": len(best.defects) if best else 0,
        "edited_steps_removed": edit.get("steps_removed"),
        "edit_recheck": edit.get("recheck"),
        "attempts": outcome.attempts, "seconds": round(seconds), "cost_sgd": str(outcome.cost_sgd),
        "state": outcome.state.value, "error": outcome.error_code,
        "answers": [p.machine_answer.model_dump() for p in solution.parts] if solution else None,
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"), "pipeline_version": PIPELINE_VERSION,
    }


class ProviderGuard:
    """Solves lost to the provider (5xx, connection, timeout on every try) are not a verdict on the pipeline: they are
    kept aside and solved again on resume. `limit` such losses in a row mean the provider is unhealthy: stop the run
    (seen 2026-11-18: 31 of 39 solve calls in 90 minutes were SoCLaaS server errors)."""

    def __init__(self, limit: int = 2) -> None:
        self.limit, self.in_a_row = limit, 0

    @staticmethod
    def lost(row: dict[str, Any]) -> bool:
        return row["state"] == "failed" and row["error"] == "model_call_failed"

    def observe(self, row: dict[str, Any]) -> bool:
        """Record a finished solve; True when it was lost to the provider."""
        self.in_a_row = self.in_a_row + 1 if self.lost(row) else 0
        return self.in_a_row > 0

    @property
    def unhealthy(self) -> bool:
        return self.in_a_row >= self.limit


def p95(values: list[float]) -> float:
    return sorted(values)[max(0, round(0.95 * len(values)) - 1)] if values else 0.0


def metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def block(rs: list[dict[str, Any]]) -> dict[str, Any]:
        scored = [r for r in rs if r["has_reference"]]
        right = [r for r in scored if r["correct"]]
        wrong = [r for r in scored if r["correct"] is False]
        trusted = ("VERIFIED", "PARTIALLY_VERIFIED")
        seconds = [float(r["seconds"]) for r in rs]
        cost = sum((Decimal(r["cost_sgd"]) for r in rs), Decimal(0))
        return {
            "problems": len(rs), "with_reference": len(scored),
            "answer_accuracy": round(len(right) / len(scored), 3) if scored else None,
            "correct": len(right), "wrong": len(wrong),
            "status": dict(Counter(r["status"] for r in rs)),
            "verified_rate": round(sum(r["status"] == "VERIFIED" for r in rs) / len(rs), 3) if rs else None,
            "false_accept": sum(r["status"] in trusted for r in wrong),
            "false_reject": sum(r["status"] == "INCORRECT" for r in right),
            "wrong_flagged_uncertain": sum(r["status"] not in trusted for r in wrong),
            "curriculum_compliant": sum(r["curriculum"] in ("COMPLIANT", "COMPLIANT_WITH_WARNINGS") for r in rs),
            "curriculum_warnings": sum(r["curriculum"] == "COMPLIANT_WITH_WARNINGS" for r in rs),
            "examiner_blocking_issues": sum(1 for r in rs if (r["examiner_blocking"] or 0) > 0),
            "errors": sum(1 for r in rs if r["error"]),
            "seconds_mean": round(statistics.mean(seconds)) if seconds else None, "seconds_p95": p95(seconds),
            "cost_sgd_total": str(cost), "cost_sgd_mean": str(round(cost / len(rs), 4)) if rs else None,
            "cost_sgd_per_correct": str(round(cost / len(right), 4)) if right else None,
            "attempts_mean": round(statistics.mean(r["attempts"] for r in rs), 2) if rs else None,
        }

    out = {"all": block(rows)}
    for topic in sorted({r["topic"] or "other" for r in rows}):
        out[topic] = block([r for r in rows if (r["topic"] or "other") == topic])
    return out


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, help="run name, e.g. baseline-v1 (resumes when it exists)")
    parser.add_argument("--split", choices=["dev", "validation", "test"], default="dev")
    parser.add_argument("--set", choices=[preview_gate.SET_NAME],
                        help="a frozen held-out set (scripts/preview_gate.py) instead of --split; test items, so it "
                             "needs --final-test")
    parser.add_argument("--final-test", action="store_true", help="allow the held-out test split")
    parser.add_argument("--only-expected", action="store_true")
    parser.add_argument("--per-topic", type=int)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--stop-at-sgd", type=Decimal, default=Decimal("8.5"))
    parser.add_argument("--report", action="store_true", help="print metrics from the results only")
    args = parser.parse_args()
    out, plan = RESULTS / f"eval-{args.run}.jsonl", RESULTS / f"eval-{args.run}.items.json"
    summary = RESULTS / f"eval-{args.run}.metrics.json"
    if args.report:
        result = metrics(read_jsonl(out))
        summary.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return
    if (args.split == "test" or args.set) and not args.final_test:
        print("The test split is held out for final comparisons; pass --final-test to use it.")
        return
    if args.set:
        problems = preview_gate.set_problems(json.loads(preview_gate.SET_FILE.read_text(encoding="utf-8")),
                                             read_jsonl(BENCH), exposed_items())
        if problems:
            print("the frozen set changed:\n  " + "\n  ".join(problems))
            return
    RESULTS.mkdir(parents=True, exist_ok=True)
    c = build_container(get_settings())
    context = run_context(c)
    if plan.exists():
        frozen = json.loads(plan.read_text(encoding="utf-8"))
        ids = frozen["ids"]
        if "context" in frozen and frozen["context"] != context:
            changed = sorted(k for k in context if frozen["context"].get(k) != context[k])
            print(f"run {args.run} was started with other solving code, settings or models ({', '.join(changed)}): "
                  "start a new run instead of mixing pipelines")
            await c.aclose()
            return
    else:
        ids = preview_gate.set_ids() if args.set else select(args)
        plan.write_text(json.dumps({"run": args.run, "split": "test" if args.set else args.split, "set": args.set,
                                    "pipeline_version": PIPELINE_VERSION, "context": context,
                                    "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "ids": ids},
                                   ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    items = {i["id"]: i for i in read_jsonl(BENCH)}
    done = {r["id"] for r in read_jsonl(out)}
    todo = [items[i] for i in ids if i not in done]
    print(f"run {args.run}: {len(ids)} problems, {len(done)} done, {len(todo)} to go", flush=True)
    gate, write = asyncio.Semaphore(args.concurrency), asyncio.Lock()
    stopped = False
    guard = ProviderGuard()
    quarantine = RESULTS / f"eval-{args.run}.provider-failures.jsonl"

    async def solve(item: dict[str, Any]) -> None:
        nonlocal stopped
        async with gate:
            status = await c.budget.status()
            if stopped or status.spent_sgd + status.reserved_sgd >= args.stop_at_sgd:
                if not stopped:
                    print(f"budget guard: SGD {status.spent_sgd + status.reserved_sgd} today, stopping", flush=True)
                stopped = True
                return
            topics = [item["topic"]] if item.get("topic") in TOPICS else []
            started = time.monotonic()
            try:
                outcome = await build_orchestrator(c).run_solve(SolveInput(item["problem_text"], topics, None))
            except Exception as exc:  # recorded in the log; the run goes on and a restart retries it
                print(f"{item['id']}: {type(exc).__name__}: {exc}", flush=True)
                return
            row = record(item, outcome, time.monotonic() - started)
            if guard.observe(row):
                async with write:
                    append_jsonl(quarantine, row)
                print(f"{row['id']}: lost to provider errors ({guard.in_a_row} in a row)", flush=True)
                if guard.unhealthy and not stopped:
                    stopped = True
                    print("provider unhealthy: stopping; resume the run later", flush=True)
                return
            async with write:
                append_jsonl(out, row)
            print(f"{row['id']:<26} {row['seconds']:>5}s SGD {row['cost_sgd']:<9} {row['status']} "
                  f"correct={row['correct']} {row['curriculum']}", flush=True)

    await asyncio.gather(*(solve(i) for i in todo))
    await c.aclose()
    result = metrics(read_jsonl(out))
    summary.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result["all"], ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
