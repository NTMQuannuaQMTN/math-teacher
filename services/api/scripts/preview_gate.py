"""Preview release gate: the frozen held-out set, its metrics, the teacher's review sheet and the gate record.

No model calls. The paid run itself is scripts/evaluate.py (needs an approved budget):

  uv run python scripts/preview_gate.py --freeze                  # writes benchmarks/splits/preview-v1.json (once)
  uv run python scripts/preview_gate.py --estimate                # worst-case spend of one run on the set
  uv run python scripts/evaluate.py --run gate-1 --set preview-v1 --final-test --concurrency 2 --stop-at-sgd 8
  uv run python scripts/preview_gate.py --review-sheet gate-1     # review packet (markdown) + sheet (CSV) to fill
  uv run python scripts/preview_gate.py --report gate-1 --review benchmarks/results/eval-gate-1.review.csv
  uv run python scripts/preview_gate.py --write-gate gate-1 --review … --reviewer "…"   # app/solvers/release_gate.json

The set: every item of the frozen v1 TEST split that was never exposed during development (v1-exposures.json) and is
not geometry (a later phase). Each item's text and reference are hashed, so an edited benchmark cannot silently change
what the gate measured. Using it for the gate spends it: after a gate run, any change made because of what the run
showed must be recorded as an exposure, and the next gate needs fresh items.

Metrics (release_gate.Bar holds the bar):
- `exact_answer_rate`: right machine answers SHOWN to students / items with a machine-checkable reference. A withheld
  right answer does not count: students did not get it.
- `wrong_lessons`: shown lessons whose machine answer is wrong. `wrong_verified`: shown lessons labelled verified that
  are wrong, by the reference or by the teacher's review.
- `step_correct_rate`: shown lessons the teacher graded correct from start to end (đúng từ đầu đến cuối) / shown
  lessons. Not measured until every shown lesson is graded.
- `provider_failure_rate`: items lost to provider errors on every try (evaluate.py sets them aside) / all items.
- `p50_seconds`, `p90_seconds`, `mean_cost_sgd`: over finished solves, withheld ones included (they cost the same).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.solvers.release_gate import GATE_FILE, RECORD_VERSION, Bar, bar_failures

ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "benchmarks" / "authentic" / "exams-2023-2026.jsonl"
SPLITS = ROOT / "benchmarks" / "splits" / "v1.json"
EXPOSURES = ROOT / "benchmarks" / "splits" / "v1-exposures.json"
RESULTS = ROOT / "benchmarks" / "results"
SET_NAME = "preview-v1"
SET_FILE = ROOT / "benchmarks" / "splits" / f"{SET_NAME}.json"
EXCLUDED_TOPICS = frozenset({"geometry"})
GRADES = {"dung": True, "đúng": True, "correct": True, "sai": False, "wrong": False}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def item_hash(item: dict[str, Any]) -> str:
    raw = json.dumps({"problem_text": item["problem_text"], "expected": item.get("expected")}, ensure_ascii=False,
                     sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


# --- the set -----------------------------------------------------------------------------------------------------

def freeze_set(items: list[dict[str, Any]], split: dict[str, str], exposed: set[str], today: str) -> dict[str, Any]:
    chosen = [i for i in items if split.get(i["id"]) == "test" and i["id"] not in exposed
              and (i.get("topic") or "other") not in EXCLUDED_TOPICS]
    return {
        "version": SET_NAME, "created_on": today,
        "rule": "v1 test split; not in v1-exposures.json; topic not geometry; in benchmark order",
        "purpose": "Held-out set of the preview solving release gate (scripts/preview_gate.py). Never used to guide "
                   "a change; record any exposure in v1-exposures.json.",
        "items": [{"id": i["id"], "topic": i.get("topic") or "other", "kind": i.get("kind"),
                   "has_reference": bool(i.get("expected")), "sha256": item_hash(i)} for i in chosen],
    }


def set_problems(frozen: dict[str, Any], items: list[dict[str, Any]], exposed: set[str]) -> list[str]:
    """Why the frozen set no longer measures what it measured when frozen (empty: intact)."""
    by_id = {i["id"]: i for i in items}
    found = []
    for entry in frozen["items"]:
        item = by_id.get(entry["id"])
        if item is None:
            found.append(f"{entry['id']}: missing from the benchmark")
        elif item_hash(item) != entry["sha256"]:
            found.append(f"{entry['id']}: text or reference changed since the set was frozen")
        if entry["id"] in exposed:
            found.append(f"{entry['id']}: exposed since the set was frozen (v1-exposures.json)")
    return found


def set_ids(path: Path = SET_FILE) -> list[str]:
    return [e["id"] for e in json.loads(path.read_text(encoding="utf-8"))["items"]]


# --- metrics -----------------------------------------------------------------------------------------------------

def percentile(values: list[float], q: float) -> float | None:
    """Nearest-rank percentile (q in 0..1)."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def read_review(path: Path | None) -> dict[str, bool | None]:
    """Teacher grades by item id: True (đúng từ đầu đến cuối), False (any wrong step or answer), None (not graded)."""
    if path is None or not path.exists():
        return {}
    grades: dict[str, bool | None] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            grade = (row.get("grade") or "").strip().lower()
            if grade and grade not in GRADES:
                raise ValueError(f"{row.get('id')}: grade must be 'dung' or 'sai', not {grade!r}")
            grades[row["id"]] = GRADES.get(grade) if grade else None
    return grades


def shown(row: dict[str, Any]) -> bool:
    return row.get("acceptance") == "accepted"


def metrics(rows: list[dict[str, Any]], lost: list[dict[str, Any]] | None = None,
            review: dict[str, bool | None] | None = None) -> dict[str, Any]:
    review = review or {}
    finished = {r["id"]: r for r in rows}  # a resumed run never repeats an id; keep the last row if it did
    rs = list(finished.values())
    lost_ids = {r["id"] for r in lost or []} - set(finished)
    total = len(rs) + len(lost_ids)
    with_ref = [r for r in rs if r.get("has_reference")]
    lessons = [r for r in rs if shown(r)]
    right_shown = [r for r in lessons if r.get("has_reference") and r.get("correct") is True]
    wrong_shown = [r for r in lessons if r.get("has_reference") and r.get("correct") is False]
    wrong_verified = [r for r in lessons if r.get("trust") == "verified"
                      and (r.get("correct") is False or review.get(r["id"]) is False)]
    graded = [review.get(r["id"]) for r in lessons]
    seconds = [float(r["seconds"]) for r in rs if r.get("seconds") is not None]
    costs = [Decimal(str(r["cost_sgd"])) for r in rs if r.get("cost_sgd") is not None]
    lost_cost = sum((Decimal(str(r.get("cost_sgd") or 0)) for r in lost or [] if r["id"] in lost_ids), Decimal(0))
    return {
        "items": total, "finished": len(rs), "lost_to_provider": len(lost_ids),
        "provider_failure_rate": round(len(lost_ids) / total, 3) if total else None,
        "with_reference": len(with_ref), "shown": len(lessons),
        "exact_answer_rate": round(len(right_shown) / len(with_ref), 3) if with_ref else None,
        "right_answers_shown": len(right_shown),
        "right_answers_withheld": sum(1 for r in with_ref if r.get("correct") is True and not shown(r)),
        "wrong_lessons": len(wrong_shown), "wrong_verified": len(wrong_verified),
        "wrong_answers_withheld": sum(1 for r in with_ref if r.get("correct") is False and not shown(r)),
        "step_correct_rate": (round(sum(1 for g in graded if g) / len(lessons), 3)
                              if lessons and all(g is not None for g in graded) else None),
        "lessons_graded": sum(1 for g in graded if g is not None),
        "trust": dict(Counter(r.get("trust") or "unknown" for r in rs)),
        "acceptance": dict(Counter(r.get("acceptance") or "none" for r in rs)),
        "p50_seconds": percentile(seconds, 0.5), "p90_seconds": percentile(seconds, 0.9),
        "max_seconds": max(seconds) if seconds else None,
        "mean_cost_sgd": float(round(sum(costs, Decimal(0)) / len(costs), 4)) if costs else None,
        "max_cost_sgd": float(max(costs)) if costs else None,
        "total_cost_sgd": str(sum(costs, Decimal(0)) + lost_cost),
        "by_topic": {t: {"items": sum(1 for r in rs if (r.get("topic") or "other") == t),
                         "shown": sum(1 for r in lessons if (r.get("topic") or "other") == t),
                         "right_shown": sum(1 for r in right_shown if (r.get("topic") or "other") == t)}
                     for t in sorted({r.get("topic") or "other" for r in rs})},
    }


def failures(rows: list[dict[str, Any]], review: dict[str, bool | None]) -> list[dict[str, Any]]:
    """Every item that cost the run a point, with the reason (the report lists them all)."""
    out = []
    for r in rows:
        why = []
        if shown(r) and r.get("correct") is False:
            why.append("wrong answer shown" + (" as VERIFIED" if r.get("trust") == "verified" else ""))
        if shown(r) and review.get(r["id"]) is False:
            why.append("teacher found a wrong step")
        if not shown(r):
            why.append(f"no lesson ({r.get('acceptance') or r.get('state')})"
                       + (": right answer withheld" if r.get("correct") is True else ""))
        if why:
            out.append({"id": r["id"], "topic": r.get("topic"), "why": why, "status": r.get("status"),
                        "seconds": r.get("seconds"), "cost_sgd": r.get("cost_sgd")})
    return out


# --- the teacher's review ----------------------------------------------------------------------------------------

def review_sheet(rows: list[dict[str, Any]], items: dict[str, dict[str, Any]]) -> tuple[str, list[dict[str, str]]]:
    """A markdown packet (problem, reference, the lesson exactly as shown) and the CSV rows to grade."""
    md = ["# Preview gate: lessons to grade", "",
          "Grade each shown lesson as a Grade 9 / chuyên teacher would: `dung` only if it is right from start to end "
          "(every step, the final answer, in curriculum); otherwise `sai`, with a note. Write grades in the CSV.", ""]
    sheet = []
    for r in rows:
        if not shown(r):
            continue
        item = items.get(r["id"], {})
        md += [f"## {r['id']} ({r.get('topic')}) — {r.get('trust')}", "", "**Đề.** " + item.get("problem_text", ""),
               "", "**Đáp án tham khảo.** " + str(item.get("reference_answer") or item.get("expected") or "—"), ""]
        for part in r.get("parts") or []:
            md.append(f"**Ý {part.get('label') or '—'}**")
            md += [f"{n}. {step}" for n, step in enumerate(part.get("steps") or [], 1)]
            md += ["", f"Kết luận: {part.get('final_answer_latex')}", ""]
        # A reference with no machine answer is still a reference: the teacher must compare it (seen in gate-1:
        # hanoi-2025-chuyen/III.2 was shown wrong under "no reference").
        unchecked = "compare with reference" if item.get("reference_answer") else "no reference"
        sheet.append({"id": r["id"], "topic": str(r.get("topic")), "trust": str(r.get("trust")),
                      "answer_check": {True: "right", False: "wrong", None: unchecked}[r.get("correct")],
                      "grade": "", "note": ""})
    return "\n".join(md) + "\n", sheet


# --- the gate record ---------------------------------------------------------------------------------------------

def gate_record(plan: dict[str, Any], run: str, result: dict[str, Any], reviewer: str, today: str) -> dict[str, Any]:
    bar = Bar()
    missing = bar_failures(bar, result)
    context = plan.get("context") or {}
    return {
        "version": RECORD_VERSION, "passed": not missing, "decided_on": today,
        "note": "Written by scripts/preview_gate.py --write-gate; app/solvers/release_gate.py re-checks everything.",
        "fingerprint": context.get("fingerprint"), "pipeline_version": context.get("pipeline_version"),
        "settings": context.get("settings") or {}, "models": context.get("models") or {},
        "eval": {"run": run, "set": plan.get("set"), "metrics": result, "bar_failures": missing},
        "human_review": {"reviewer": reviewer, "reviewed_on": today, "lessons": result.get("lessons_graded")},
        "bar": asdict(bar),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true", help=f"write {SET_FILE.name} (refuses to overwrite)")
    parser.add_argument("--estimate", action="store_true", help="worst-case spend of one run on the set")
    parser.add_argument("--report", metavar="RUN")
    parser.add_argument("--review-sheet", metavar="RUN")
    parser.add_argument("--write-gate", metavar="RUN")
    parser.add_argument("--review", type=Path, help="the graded CSV")
    parser.add_argument("--reviewer", help="who graded the lessons (with --write-gate)")
    args = parser.parse_args(argv)
    items = read_jsonl(BENCH)
    exposed = {e["item"] for e in json.loads(EXPOSURES.read_text(encoding="utf-8"))["exposures"]}
    today = datetime.now(UTC).date().isoformat()

    if args.freeze:
        if SET_FILE.exists():
            print(f"{SET_FILE} exists: a frozen set is never rewritten")
            return 1
        frozen = freeze_set(items, json.loads(SPLITS.read_text(encoding="utf-8"))["items"], exposed, today)
        SET_FILE.write_text(json.dumps(frozen, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{SET_FILE}: {len(frozen['items'])} items")
        return 0
    frozen = json.loads(SET_FILE.read_text(encoding="utf-8"))
    problems = set_problems(frozen, items, exposed)
    if problems:
        print("the frozen set changed:\n  " + "\n  ".join(problems))
        return 1
    if args.estimate:
        from app.config import get_settings

        cap = get_settings().question_budget_sgd
        n = len(frozen["items"])
        print(json.dumps({"items": n, "question_budget_sgd": str(cap), "worst_case_sgd": str(cap * n),
                          "with_reference": sum(e["has_reference"] for e in frozen["items"]),
                          "topics": dict(Counter(e["topic"] for e in frozen["items"]))}, indent=1))
        return 0
    run = args.report or args.review_sheet or args.write_gate
    if not run:
        parser.print_help()
        return 2
    rows = read_jsonl(RESULTS / f"eval-{run}.jsonl")
    lost = read_jsonl(RESULTS / f"eval-{run}.provider-failures.jsonl")
    plan = json.loads((RESULTS / f"eval-{run}.items.json").read_text(encoding="utf-8"))
    if plan.get("set") != SET_NAME or sorted(plan["ids"]) != sorted(set_ids()):
        print(f"run {run} did not evaluate the frozen {SET_NAME} set")
        return 1
    if args.review_sheet:
        md, sheet = review_sheet(rows, {i["id"]: i for i in items})
        (RESULTS / f"eval-{run}.review.md").write_text(md, encoding="utf-8")
        with (RESULTS / f"eval-{run}.review.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["id", "topic", "trust", "answer_check", "grade", "note"])
            writer.writeheader()
            writer.writerows(sheet)
        print(f"{len(sheet)} lessons to grade: eval-{run}.review.md / eval-{run}.review.csv")
        return 0
    review = read_review(args.review)
    result = metrics(rows, lost, review)
    report = {"run": run, "metrics": result, "bar_failures": bar_failures(Bar(), result),
              "failures": failures(rows, review)}
    if args.report:
        (RESULTS / f"eval-{run}.gate-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                                                              encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return 0
    if not args.reviewer or args.review is None:
        print("--write-gate needs --review (the graded CSV) and --reviewer")
        return 1
    record = gate_record(plan, run, result, args.reviewer, today)
    GATE_FILE.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"passed": record["passed"], "bar_failures": record["eval"]["bar_failures"]}, indent=1))
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
