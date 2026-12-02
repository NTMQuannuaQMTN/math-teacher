"""Fact-dependent refutations need an exact, domain-verified WITNESS before they become examiner notes (2026-12-01).

Reproduced defect: "Cho số nguyên $x$ thỏa mãn $2x^2=1$" made "$2x^2+1 = x^2+1$" a certain error (sides 2 and 3/2)
although no integer satisfies the hypothesis. Every text here is written for the test.
"""

from __future__ import annotations

import pytest
import sympy as sp

from app.verification import equality_claims as eq

from .test_equality_claims import solution

EMPTY = "Cho số nguyên $x$ thỏa mãn $2x^2=1$. Rút gọn biểu thức."


def analysis(problem: str, *steps: str) -> eq.Analysis:
    return eq.analyse(problem, solution(*steps))


def reported(problem: str, *steps: str) -> list[eq.LinkCheck]:
    return [c for c in analysis(problem, *steps).checks if c.reportable]


def witness(check: eq.LinkCheck) -> dict[str, sp.Expr]:
    assert check.search is not None and check.search["outcome"] == "found"
    return {k: sp.sympify(v) for k, v in check.search["point"].items()}


# 1. the reproduced empty integer domain -------------------------------------------------------------------------------

async def test_the_empty_integer_domain_gives_no_note_on_both_public_paths() -> None:
    for result in (analysis(EMPTY, "Ta có $2x^2+1 = x^2+1$."),
                   await eq.analyse_bounded(EMPTY, solution("Ta có $2x^2+1 = x^2+1$."))):
        assert result.status == "complete" and eq.examiner_notes(result) == []
        (check,) = result.checks
        assert (check.outcome, check.certified, check.reportable) == ("inconclusive", False, False)
        assert check.search["purpose"] == "witness for a fact-dependent refutation"
        assert check.search["outcome"] == "none" and check.why_not_reported.startswith("no verified witness")


# 2. stated values that violate the problem's domain -------------------------------------------------------------------

@pytest.mark.parametrize("problem", [
    "Cho số nguyên dương $x$ thỏa mãn $2x = 1$.",  # x = 1/2: not an integer
    "Cho số thực dương $x$ thỏa mãn $x + 2 = 0$.",  # x = -2: not positive
])
def test_a_stated_value_outside_the_domain_is_not_a_witness(problem: str) -> None:
    result = analysis(problem, "Ta có $x^2 + x = 1$.")
    assert eq.examiner_notes(result) == []
    (check,) = result.checks
    assert check.outcome == "inconclusive" and "stated values" in check.detail


# 3. a constant remainder with no feasible domain point ----------------------------------------------------------------

def test_a_constant_remainder_without_a_feasible_point_is_inconclusive() -> None:
    problem = "Cho số thực dương $x$ thỏa mãn $x^2 + 3x + 2 = 0$."  # roots -1, -2: neither positive
    result = analysis(problem, "Ta có $x^2 + 3x + 5 = 4$.")
    assert eq.examiner_notes(result) == []
    assert result.checks[0].detail.startswith("constant difference given the stated facts")


# 4. finitely many points, all excluded by a written domain guard ------------------------------------------------------

def test_finite_points_all_excluded_by_a_written_guard() -> None:
    problem = "Cho số thực $x$ thỏa mãn $x^2 = 1$ và $\\frac{x^2-1}{x^2-1} = 1$."  # x ≠ ±1: no valid point
    assert eq.examiner_notes(analysis(problem, "Ta có $x^2 + x = 0$.")) == []
    assert eq.examiner_notes(analysis(problem, "Ta có $x^2 + 3 = 5$.")) == []  # a constant remainder, too


# 5. a satisfiable problem where only some roots are valid -------------------------------------------------------------

async def test_only_the_valid_root_is_a_witness() -> None:
    problem = "Cho số thực dương $x$ thỏa mãn $x^2 = 4$."
    result = await eq.analyse_bounded(problem, solution("Ta có $x^2 + x = 2$."))  # false at 2; true at -2 (excluded)
    (check,) = [c for c in result.checks if c.reportable]
    assert witness(check) == {"x": 2} and "Ví dụ đã kiểm tra chính xác" in eq.examiner_notes(result)[0]
    irrational = analysis("Cho số thực dương $x$ thỏa mãn $x^2 = 2$.", "Ta có $x^2 + x = 2$.")
    (check,) = [c for c in irrational.checks if c.reportable]  # x = √2: an exact algebraic witness
    assert witness(check) == {"x": sp.sqrt(2)}
    assert eq.examiner_notes(analysis("Cho số thực $x$ thỏa mãn $x^2 = 4$.", "Ta có $x^2 + x = 2$.")) == []


# 6. a condition on another letter that a partial witness would leave unchecked ----------------------------------------

@pytest.mark.parametrize("problem", [
    "Cho các số thực $x, y$ thỏa mãn $x^2 = 4$ và $x + y^2 = -10$.",  # y² = -12 or -8: no real y
    "Cho các số thực $x, z$ thỏa mãn $x^2 = 4$ và $z^2 = -1$.",  # disconnected, and still infeasible
])
def test_every_letter_of_every_condition_must_be_assigned(problem: str) -> None:
    assert eq.examiner_notes(analysis(problem, "Ta có $x^2 + 1 = 4$.")) == []


async def test_a_feasible_additional_letter_is_assigned_and_checked() -> None:
    problem = "Cho các số thực $x, y$ thỏa mãn $x^2 = 4$ và $x + y^2 = 7$."
    result = await eq.analyse_bounded(problem, solution("Ta có $x^2 + 1 = 4$."))
    (check,) = [c for c in result.checks if c.reportable]
    p = witness(check)
    assert p["x"] ** 2 == 4 and p["x"] + p["y"] ** 2 == 7  # (x, y) = (-2, 3): x = 2 needs y = √5, off the grid
    assert any("x + y^{2} = 7" in v or "y^{2} + x" in v or "x + y^{2}" in v for v in check.search["verified"])


# 7. the solution's own restriction never strengthens a rejection ------------------------------------------------------

def test_an_unproved_solution_restriction_cannot_exclude_the_point_where_the_claim_holds() -> None:
    problem = "Cho số thực $x$ thỏa mãn $x^2 = 4$."
    steps = ("Vì $x > 0$ nên ta xét tiếp.", "Ta có $x^2 + x = 2$.")  # true at x = -2; only x > 0 (unproved) excludes it
    assert eq.examiner_notes(analysis(problem, *steps)) == []
    assert reported("Cho số thực dương $x$ thỏa mãn $x^2 = 4$.", *steps)  # the problem's own domain: refuted


# 8. unsupported conditions and unresolved scope -----------------------------------------------------------------------

@pytest.mark.parametrize("problem", [
    "Cho số $x$ thỏa mãn $x^2 = 4$ và $x$ là số nguyên tố.",
    "Cho hai số $x, y$ thỏa mãn $x^2 = 4$, trong đó có một số là số nguyên.",
    "Cho số thực $x$ thỏa mãn $x^2 = 4$ và $|x - 1| = 3$.",
])
def test_unsupported_or_unresolved_conditions_are_inconclusive(problem: str) -> None:
    result = analysis(problem, "Ta có $x^2 + 1 = 4$.")
    assert eq.examiner_notes(result) == []
    assert all(c.search["outcome"] == "incomplete" for c in result.checks if c.search)


# 9. nearby genuine errors keep exact, valid witnesses -----------------------------------------------------------------

async def test_genuine_fact_dependent_errors_keep_their_notes_with_witnesses() -> None:
    problem = "Cho số nguyên $x$ thỏa mãn $2x^2 = 8$."  # x = ±2
    result = await eq.analyse_bounded(problem, solution("Ta có $2x^2+1 = x^2+1$."))
    (check,) = [c for c in result.checks if c.reportable]
    p = witness(check)
    assert p["x"] in (2, -2) and check.at_witness == ["9", "5"]
    note = eq.examiner_notes(result)[0]
    assert "là SAI" in note and "Ví dụ đã kiểm tra chính xác" in note and "chẳng hạn" not in note.split("Ví dụ")[0]
    stated = reported("Cho số nguyên dương $x$ thỏa mãn $2x = 6$.", "Ta có $x^2 + x = 10$.")  # x = 3: 12 ≠ 10
    assert len(stated) == 1 and witness(stated[0]) == {"x": 3}


# 10. true transformations give no rejection ---------------------------------------------------------------------------

@pytest.mark.parametrize(("problem", "step"), [
    ("Cho số nguyên $x$ thỏa mãn $2x^2 = 8$.", "Ta có $2x^2 + 1 = x^2 + 5$."),
    ("Cho số thực dương $x$ thỏa mãn $x^2 = 4$.", "Ta có $x^2 + x = 6$."),
    ("Cho các số thực $x, y$ thỏa mãn $x^2 = 4$ và $x + y^2 = 7$.", "Ta có $x^2 + 1 = 5$."),
    (EMPTY, "Ta có $4x^2 = 2$."),
])
def test_true_steps_give_no_note(problem: str, step: str) -> None:
    assert eq.examiner_notes(analysis(problem, step)) == []
