"""hanoi-2025-chuyen/III.2 (lesson 2 of the gate-1 review): complete or withhold, never an incomplete set as complete.

"Tìm tất cả các số hữu tỉ dương m, n sao cho m + n + mn, 1/m + 1/n + 1/(mn) và m/n đều là số nguyên." The reference has
five pairs: (1; 1), (1; 1/2), (2; 1), (2; 1/3), (3; 1/2).

Saved outputs (tests/fixtures/hanoi_2025_III2/saved.json, no model call):
- gate-1 (2026-12-24) SHOWED students a lesson (best effort, "answer_not_checked") with five pairs (1; 1), (1; 2),
  (2; 1), (2; 3), (3; 2): it assumed mn is an integer and treated m, n as symmetric. The examiner called it correct.
- the 2026-12-28 regeneration returned (1; 1) alone; withheld only because the examiner reported 4 blocking findings.

Root cause of "no check": the formalizer could not write "an EXPRESSION in rational unknowns is an integer" (its rules
said: put integrality in the domain), and check_solutions had no completeness search over the rationals, so either
answer was unchecked and only the examiner stood between it and a student. Fix: the formalizer writes each such
condition as Mod(expression, 1) over the rational domain, and check_solutions searches every p/q with |p|, q ≤ bound
exactly. A solution it finds outside the claimed set refutes the answer (INCORRECT → withheld) even when the examiner
finds nothing; finding nothing more is only a bounded check (never VERIFIED).

Limit (not covered offline): the formalizer is a model; that it writes this template for this problem is untested
here. The formalization below is hand-written in the form its rule asks for.
"""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from app.agents.critic import Critique
from app.diagnostics.evidence import digest
from app.solvers import prompts
from app.solvers.schemas import Formalization, ModelSolution
from app.tools import checks
from app.tools.sandbox import run_check
from app.verification import acceptance, trust
from app.verification.verdict import verify_solution

SAVED: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "hanoi_2025_III2" / "saved.json").read_text(encoding="utf-8"))
TEMPLATE = SAVED["formalization"]["parts"][0]["template"]
REFERENCE = SAVED["reference_solutions"]


def check(solutions: list[dict[str, str]]) -> dict[str, Any]:
    return checks.check_solutions({**TEMPLATE, "solutions": solutions})


def as_pairs(points: list[dict[str, str]]) -> set[tuple[Fraction, Fraction]]:
    return {(Fraction(p["m"]), Fraction(p["n"])) for p in points}


def brute_force(bound: int) -> set[tuple[Fraction, Fraction]]:
    """Independent of checks.py: the problem's conditions read directly, over p/q with p, q ≤ bound."""
    values = {Fraction(p, q) for p in range(1, bound + 1) for q in range(1, bound + 1)}
    return {(m, n) for m in values for n in values
            if (m + n + m * n).denominator == 1 and (1 / m + 1 / n + 1 / (m * n)).denominator == 1
            and (m / n).denominator == 1}


def test_the_saved_outputs_are_what_the_review_describes() -> None:
    assert SAVED["gate_1"]["trust"] == "best_effort" and SAVED["gate_1"]["acceptance"] == "accepted"
    assert as_pairs(SAVED["gate_1"]["part"]["machine_answer"]["solutions"]) == {
        (1, 1), (1, 2), (2, 1), (2, 3), (3, 2)}
    assert SAVED["regen"]["acceptance"] == "blocking_findings"
    assert as_pairs(SAVED["regen"]["machine_answer"]["solutions"]) == {(1, 1)}
    assert as_pairs(REFERENCE) == brute_force(24)  # the reference is right


def test_the_regenerated_single_pair_is_refuted_with_every_missing_pair() -> None:
    result = check(SAVED["regen"]["machine_answer"]["solutions"])
    assert result["outcome"] == "refuted" and result["strength"] == "bounded"
    assert as_pairs(result["data"]["missing"]) == as_pairs(REFERENCE) - {(1, 1)}
    assert "Thiếu nghiệm" in result["detail"] and "(1; 1/2)" in result["detail"]


def test_the_gate_1_pairs_are_refuted_exactly() -> None:
    result = check(SAVED["gate_1"]["part"]["machine_answer"]["solutions"])
    assert result["outcome"] == "refuted" and result["strength"] == "exact"  # (1; 2): m/n = 1/2 is not an integer


def test_the_reference_set_is_only_a_bounded_confirmation() -> None:
    result = check(REFERENCE)
    assert result["outcome"] == "confirmed" and result["strength"] == "bounded"  # never exact: no proof
    assert as_pairs(result["data"]["found"]) == as_pairs(REFERENCE)
    assert "chưa phải chứng minh" in result["detail"]


@pytest.mark.parametrize("drop", range(5))
def test_any_incomplete_subset_is_refuted(drop: int) -> None:
    subset = [p for i, p in enumerate(REFERENCE) if i != drop]
    result = check(subset)
    assert result["outcome"] == "refuted" and as_pairs(result["data"]["missing"]) == {as_pairs([REFERENCE[drop]]).pop()}


def test_a_set_with_an_extra_pair_is_refuted() -> None:
    assert check([*REFERENCE, {"m": "1/2", "n": "1"}])["outcome"] == "refuted"  # m/n = 1/2


def test_nothing_found_when_every_point_fails_to_evaluate_is_inconclusive() -> None:
    result = checks.check_solutions({"variables": ["x"], "domain": "rational", "equations": ["Mod(gcd(x, 2), 1)"],
                                     "conditions": [], "solutions": []})
    assert result["outcome"] == "inconclusive"  # never a confirmation it could not compute


def test_too_many_unknowns_for_the_search_is_inconclusive() -> None:
    names = [f"x{i}" for i in range(7)]
    result = checks.check_solutions({"variables": names, "domain": "rational",
                                     "equations": [f"Mod({'+'.join(names)}, 1)"], "conditions": [],
                                     "solutions": [{n: "0" for n in names}]})
    assert result["outcome"] == "inconclusive" and result["strength"] == "none"


def test_rational_domain_without_mod_is_still_solved_exactly() -> None:
    """The search runs only when SymPy cannot solve; a plain rational-domain equation keeps its exact result."""
    result = checks.check_solutions({"variables": ["x"], "equations": ["x^2-4=0"], "solutions": [{"x": "2"}],
                                     "domain": "rational", "conditions": ["x>0"]})
    assert result["outcome"] == "confirmed" and result["strength"] == "exact"  # SymPy still solves what it can


def solution_with(machine_answer: dict[str, Any], final_answer: str, steps: list[str]) -> ModelSolution:
    return ModelSolution.model_validate({
        "solved": True, "unsolved_reason_vi": None, "approach_vi": "", "techniques": [],
        "parts": [{"label": "", "answer_kind": "solution_set", "final_answer_latex": final_answer,
                   "machine_answer": machine_answer, "steps": steps}]})


EXAMINER_SAYS_CORRECT = Critique(verdict="correct", issues=[], confidence=0.9)  # what gate-1's examiner said


async def decide(solution: ModelSolution) -> tuple[str, acceptance.Acceptance]:
    formal = Formalization.model_validate(SAVED["formalization"])
    verdicts, evidence, status = await verify_solution(formal, solution, run_check)
    decision = acceptance.assess(solution=solution, status=status, verdicts=verdicts, evidence=evidence,
                                 critique=EXAMINER_SAYS_CORRECT, reviewed_digest=digest(solution), defects=[])
    return status, decision


def shown_to_students(decision: acceptance.Acceptance, status: str) -> tuple[trust.Trust, list[Any]]:
    stored = {"solution": {}, "acceptance": decision.record()}
    view = acceptance.presented(stored, status, "COMPLIANT")
    return trust.assess(view, ocr_doubt=False, stale=False), view.result["solution"].get("parts", [])


async def test_the_gate_1_lesson_is_withheld_even_when_the_examiner_calls_it_correct() -> None:
    part = SAVED["gate_1"]["part"]
    solution = solution_with(part["machine_answer"], part["final_answer_latex"], part["steps"])
    status, decision = await decide(solution)
    assert status == "INCORRECT" and decision.withheld and decision.reason == "answer_refuted"
    label, parts = shown_to_students(decision, status)
    assert label.level == "none" and parts == []


async def test_the_regenerated_single_pair_is_withheld_without_the_examiner_findings() -> None:
    """Captured: (1; 1) alone was withheld only by 4 examiner findings. With a clean examiner it is still withheld:
    the search finds four pairs it leaves out. Its text was not saved; the steps here are a placeholder."""
    solution = solution_with(SAVED["regen"]["machine_answer"], "Vậy $(m; n) = (1; 1)$.",
                             ["(Văn bản lời giải của lần chạy 2026-12-28 không được lưu.)"])
    status, decision = await decide(solution)
    assert status == "INCORRECT" and decision.withheld
    label, parts = shown_to_students(decision, status)
    assert label.level == "none" and parts == []


async def test_the_complete_set_is_shown_as_best_effort_never_verified() -> None:
    final = "Vậy $(m; n) \\in \\{(1; 1); (1; \\tfrac12); (2; 1); (2; \\tfrac13); (3; \\tfrac12)\\}$."
    solution = solution_with({"solutions": REFERENCE, "value": None, "point": None}, final, ["Lời giải đầy đủ."])
    status, decision = await decide(solution)
    assert status == "PARTIALLY_VERIFIED" and decision.accepted
    label, _ = shown_to_students(decision, status)
    assert label.level == "best_effort" and "answer_partially_checked" in label.reasons


def test_the_formalizer_is_told_how_to_write_integrality_of_an_expression() -> None:
    assert '"Mod(expression, 1)"' in prompts.FORMALIZE_SYSTEM and 'domain "rational"' in prompts.FORMALIZE_SYSTEM
    # the example is a different problem: the test item's conditions are not in the prompt
    assert "m/n" not in prompts.FORMALIZE_SYSTEM and "1/(m*n)" not in prompts.FORMALIZE_SYSTEM
