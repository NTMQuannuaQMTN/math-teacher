"""The preview gate's frozen set, metrics, review sheet and record (scripts/preview_gate.py), and the solving budget
plan (scripts/solve_cost_model.py). No database, no model calls."""

from __future__ import annotations

import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _load(name: str) -> Any:
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(f"{name}_script", SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"{name}_script"] = module
    spec.loader.exec_module(module)
    return module


gate = _load("preview_gate")
cost = _load("solve_cost_model")


def item(id_: str, topic: str = "algebra", expected: Any = None) -> dict[str, Any]:
    return {"id": id_, "topic": topic, "kind": "compute", "problem_text": f"Đề {id_}", "expected": expected}


def test_the_set_is_the_unexposed_non_geometry_test_split() -> None:
    items = [item("a"), item("b", "geometry"), item("c"), item("d"), item("e", "other", {"value": "1"})]
    split = {"a": "test", "b": "test", "c": "test", "d": "dev", "e": "test"}
    frozen = gate.freeze_set(items, split, exposed={"c"}, today="2026-12-23")
    assert [e["id"] for e in frozen["items"]] == ["a", "e"]
    assert [e["has_reference"] for e in frozen["items"]] == [False, True]


def test_an_edited_or_newly_exposed_item_breaks_the_set() -> None:
    items = [item("a"), item("e", expected={"value": "1"})]
    frozen = gate.freeze_set(items, {"a": "test", "e": "test"}, exposed=set(), today="2026-12-23")
    assert gate.set_problems(frozen, items, set()) == []
    edited = [item("a"), item("e", expected={"value": "2"})]
    assert gate.set_problems(frozen, edited, set()) == ["e: text or reference changed since the set was frozen"]
    assert gate.set_problems(frozen, items, {"a"}) == ["a: exposed since the set was frozen (v1-exposures.json)"]
    assert gate.set_problems(frozen, items[:1], set()) == ["e: missing from the benchmark"]


def test_the_committed_set_is_unchanged_but_spent_by_the_gate1_clarity_fix() -> None:
    frozen = json.loads(gate.SET_FILE.read_text(encoding="utf-8"))
    exposed = {e["item"] for e in json.loads(gate.EXPOSURES.read_text(encoding="utf-8"))["exposures"]}
    # 2026-12-27: the seven lessons the teacher's gate-1 grades named shaped the clarity rules (solve-2026.12.1), so
    # they are recorded as exposed and the set cannot measure that change. Text and references are unchanged.
    assert gate.set_problems(frozen, gate.read_jsonl(gate.BENCH), exposed) == [
        f"{i}: exposed since the set was frozen (v1-exposures.json)" for i in (
            "hanoi-2025-chuyen/III.2", "hanoi-2025-chuyen/V.1", "hcm-2025-chuyen/2b", "ptnk-2026-chuyen/3",
            "ptnk-2026-chuyen/5", "angiang-2023-chuyen/3", "phuyen-2023-chuyen/2b")]  # in the set's order
    assert len(frozen["items"]) == 23 and sum(e["has_reference"] for e in frozen["items"]) == 13
    assert not {"ptnk-2026-chuyen/1", "ptnk-2026-chuyen/4"} & {e["id"] for e in frozen["items"]}
    assert "geometry" not in {e["topic"] for e in frozen["items"]}


def row(id_: str, *, shown: bool, correct: bool | None, trust: str = "best_effort", seconds: float = 100,
        cost_sgd: str = "0.10", topic: str = "algebra") -> dict[str, Any]:
    return {"id": id_, "topic": topic, "has_reference": correct is not None, "correct": correct,
            "acceptance": "accepted" if shown else "blocking_findings", "trust": trust, "seconds": seconds,
            "cost_sgd": cost_sgd, "state": "done", "status": "VERIFIED" if trust == "verified" else "UNVERIFIED",
            "parts": [{"label": "", "steps": ["Bước 1"], "final_answer_latex": "$x=1$"}] if shown else None}


ROWS = [
    row("r1", shown=True, correct=True, trust="verified", seconds=60),
    row("r2", shown=True, correct=False, seconds=120),  # wrong answer shown (best effort)
    row("r3", shown=False, correct=True, seconds=300),  # right answer withheld: does not count
    row("r4", shown=True, correct=None, seconds=900, topic="number_theory"),  # a proof
    row("r5", shown=False, correct=None, seconds=200, cost_sgd="0.30"),
]


def test_metrics_count_only_what_students_were_shown() -> None:
    m = gate.metrics(ROWS, lost=[{"id": "r6", "cost_sgd": "0.05"}, {"id": "r1"}])
    assert m["items"] == 6 and m["lost_to_provider"] == 1 and m["provider_failure_rate"] == round(1 / 6, 3)
    assert m["with_reference"] == 3 and m["shown"] == 3
    assert m["exact_answer_rate"] == round(1 / 3, 3)
    assert m["right_answers_withheld"] == 1 and m["wrong_lessons"] == 1 and m["wrong_verified"] == 0
    assert m["step_correct_rate"] is None and m["lessons_graded"] == 0  # not measured until every lesson is graded
    assert m["p50_seconds"] == 200 and m["p90_seconds"] == 900
    assert m["mean_cost_sgd"] == 0.14 and m["total_cost_sgd"] == "0.75"  # the lost solve's spend is included
    assert m["by_topic"]["number_theory"] == {"items": 1, "shown": 1, "right_shown": 0}


def test_the_teachers_grades_set_step_correctness_and_catch_wrong_verified_lessons() -> None:
    m = gate.metrics(ROWS, review={"r1": False, "r2": False, "r4": True})
    assert m["step_correct_rate"] == round(1 / 3, 3) and m["lessons_graded"] == 3
    assert m["wrong_verified"] == 1  # r1 is labelled verified, and the teacher found a wrong step
    reasons = {f["id"]: f["why"] for f in gate.failures(ROWS, {"r1": False})}
    assert reasons["r1"] == ["teacher found a wrong step"]
    assert reasons["r2"] == ["wrong answer shown"]
    assert reasons["r3"] == ["no lesson (blocking_findings): right answer withheld"]
    assert "r4" not in reasons


def test_review_sheet_lists_only_shown_lessons_and_grades_parse_strictly(tmp_path: Path) -> None:
    md, sheet = gate.review_sheet(ROWS, {r["id"]: item(r["id"]) for r in ROWS})
    assert [s["id"] for s in sheet] == ["r1", "r2", "r4"]
    assert "Bước 1" in md and "Đề r1" in md and "r3" not in md
    assert [s["answer_check"] for s in sheet] == ["right", "wrong", "no reference"]
    # A reference without a machine answer (gate-1: hanoi-2025-chuyen/III.2, shown wrong) is not "no reference".
    _, sheet = gate.review_sheet(ROWS, {r["id"]: {**item(r["id"]), "reference_answer": "$(1; 1)$"} for r in ROWS})
    assert [s["answer_check"] for s in sheet] == ["right", "wrong", "compare with reference"]
    path = tmp_path / "review.csv"
    path.write_text("id,topic,trust,answer_check,grade,note\nr1,a,verified,right,dung,\nr2,a,b,wrong,SAI,x\n"
                    "r4,a,b,none,,\n", encoding="utf-8")
    assert gate.read_review(path) == {"r1": True, "r2": False, "r4": None}
    path.write_text("id,grade\nr1,ok\n", encoding="utf-8")
    with pytest.raises(ValueError, match="dung"):
        gate.read_review(path)


def test_gate_record_passes_only_when_the_bar_is_met() -> None:
    plan = {"set": "preview-v1", "context": {"fingerprint": "f", "pipeline_version": "p", "settings": {"a": "1"},
                                             "models": {"reasoning": "m"}}}
    failing = gate.gate_record(plan, "gate-1", gate.metrics(ROWS, review={"r1": True, "r2": True, "r4": True}),
                               "GV", "2027-01-10")
    assert failing["passed"] is False and failing["eval"]["bar_failures"]
    assert failing["fingerprint"] == "f" and failing["human_review"]["lessons"] == 3
    good = [row(f"g{i}", shown=True, correct=True, trust="verified", cost_sgd="0.09") for i in range(20)]
    passing = gate.gate_record(plan, "gate-2", gate.metrics(good, review={r["id"]: True for r in good}), "GV", "d")
    assert passing["passed"] is True and passing["eval"]["bar_failures"] == []


def test_cost_plan_under_the_preview_limits() -> None:
    p = cost.plan(mean_cost=Decimal("0.10"), delivery_rate=Decimal("0.5"), monthly=Decimal("45"),
                  solving_daily=Decimal("1.00"), question_cap=Decimal("0.30"), solves_per_user_day=3, users=300,
                  ocr_pages_per_user=4)
    assert p["max_solves_in_flight"] == 3
    assert p["fresh_solves_per_day"] == {"typical": 10, "worst": 3}
    assert p["ocr_month_sgd"] == {"typical": "10.47", "worst": "27.71"}
    assert p["solving_month_sgd"] == {"typical": "30.00", "worst": "17.29"}  # worst-case OCR leaves less
    assert p["fresh_solves_per_month"] == {"typical": 300, "worst": 57}
    assert p["delivered_lessons_per_month"] == {"typical": 150, "worst": 28}
    assert p["users_at_limit_exhaust_day"] == 4


def test_cost_observations_leave_out_geometry() -> None:
    seen = cost.observed(cost.OBSERVATIONS)
    assert seen["runs"] == 8 and seen["delivered"] == 3
    assert seen["max_cost_sgd"] == Decimal("0.143371") and seen["p90_seconds"] == 950.9
