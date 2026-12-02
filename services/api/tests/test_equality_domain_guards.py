"""Domain guards of WRITTEN expressions and stated integer domains in the equality checker (2026-12-01).

Two reproduced soundness bugs: a cancelled denominator lost its restriction (x = 2 reported for (x-2)/(x-2)), and a
trailing integer qualifier was missed (x = 1/2 reported where "đều là số nguyên"). Every text here is written for the
test. Counterexamples are checked against the ORIGINAL expression domains, never by steering the search grid.
"""

from __future__ import annotations

import pytest
import sympy as sp

from app.verification import equality_claims as eq

from .test_equality_claims import solution

CASE_A = "Cho các số thực $x,y$ thỏa mãn $x^2=4$ và $\\frac{x-2}{x-2}=1$. Rút gọn biểu thức."
STEP_A = "Ta có $(x+2)y = xy+2y = 2xy+4y$."
CASE_B = "Cho hai số $x,y$ thỏa mãn $2x^2-5x+2=0$ và đều là số nguyên. Rút gọn biểu thức."
STEP_B = "Ta có $(2x-4)y = 2xy-4y = 4xy-8y$."
X, Y, Z = sp.symbols("Vx Vy Vz")


def notes(problem: str, *steps: str) -> list[str]:
    return eq.examiner_notes(eq.analyse(problem, solution(*steps)))


def found(problem: str, *steps: str) -> list[eq.LinkCheck]:
    return [c for c in eq.analyse(problem, solution(*steps)).checks if c.reportable]


def point(check: eq.LinkCheck) -> dict[str, sp.Rational]:
    assert check.search is not None
    return {k: sp.Rational(v) for k, v in check.search["point"].items()}


# --- the two reproductions --------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("problem", "step"), [(CASE_A, STEP_A), (CASE_B, STEP_B)])
async def test_the_exact_reproductions_give_no_note(problem: str, step: str) -> None:
    assert notes(problem, step) == []
    bounded = await eq.analyse_bounded(problem, solution(step))  # the app's entry point
    assert bounded.status == "complete" and eq.examiner_notes(bounded) == []
    (check,) = [c for c in bounded.checks if c.search]
    assert check.search["outcome"] == "none" and check.outcome != "confirmed"  # inconclusive, not "proved"


def test_case_a_verification_rejects_x_2_against_the_original_domain() -> None:
    scope = eq._Reader(eq.Analysis()).problem(CASE_A)
    assert [r.shown for r in scope.restrictions] == ["$x - 2 \\ne 0$ (đề bài, mẫu số)"]  # kept although 1 = 1
    hypothesis = [f for f in scope.facts if f.source == "hypothesis"]
    lhs, rhs = X * Y + 2 * Y, 2 * X * Y + 4 * Y
    two = {X: sp.Integer(2), Y: sp.Integer(2)}
    assert eq._verify_point(two, lhs, rhs, hypothesis, scope.restrictions, scope.integers)[0] is False
    minus_two = {X: sp.Integer(-2), Y: sp.Integer(2)}  # valid, but the step is true there: no counterexample
    assert eq._verify_point(minus_two, lhs, rhs, hypothesis, scope.restrictions, scope.integers)[0] is False


def test_case_b_verification_rejects_one_half_against_the_integer_domain() -> None:
    scope = eq._Reader(eq.Analysis()).problem(CASE_B)
    assert {"Vx", "Vy"} <= scope.integers
    hypothesis = [f for f in scope.facts if f.source == "hypothesis"]
    lhs, rhs = 2 * X * Y - 4 * Y, 4 * X * Y - 8 * Y
    half = {X: sp.Rational(1, 2), Y: sp.Integer(2)}
    assert eq._verify_point(half, lhs, rhs, hypothesis, scope.restrictions, scope.integers)[0] is False


def test_nearby_genuinely_false_transformations_still_get_valid_witnesses() -> None:
    (a,) = found(CASE_A, "Ta có $(x+2)y = xy+2y = 3xy+2y$.")  # false at x = -2: 0 vs -4y
    assert point(a)["x"] == -2 and point(a)["y"] != 0
    (b,) = found(CASE_B, "Ta có $(2x-4)y = 2xy-4y = 2xy-3y$.")  # false at x = 2: 0 vs y
    assert point(b)["x"] == 2 and point(b)["x"].is_Integer and point(b)["y"].is_Integer


# --- guards through definitions, substitutions, several denominators, radicals ----------------------------------------

DEFINED = "Cho các số thực $x, y$ thỏa mãn $x^2 = 4$. Xét $Q = \\frac{(x-2)y}{x-2}$."


def test_a_cancelled_denominator_inside_a_definition_and_after_substitution() -> None:
    assert notes(DEFINED, "Ta có $Q + 2xy = y + 2xy = y - 4y$.") == []  # true at x = -2, the only valid value
    assert notes(DEFINED, "Ta có $2xy + y = y - 4y = -3y$.") == []  # Q not even mentioned: its domain still holds
    (check,) = found(DEFINED, "Ta có $Q + 2xy = y + 2xy = y + 4y$.")  # false at x = -2
    assert point(check)["x"] == -2
    sub = solution("Đặt $t = \\frac{y}{x-2}$.", "Ta có $(x+2)y = xy+2y = 2xy+4y$.")
    assert eq.examiner_notes(eq.analyse("Cho các số thực $x, y$ thỏa mãn $x^2 = 4$.", sub)) == []


def test_several_denominators_and_radical_domains() -> None:
    problem = ("Cho các số thực $x, y$ thỏa mãn $x^3 - 6x^2 + 11x - 6 = 0$ và "
               "$\\frac{x-1}{x-1} + \\frac{x-3}{x-3} = 2$.")  # roots 1, 2, 3; only x = 2 is allowed
    assert notes(problem, "Ta có $(x-2)y = xy-2y = 3xy-6y$.") == []
    radical = "Cho các số thực $x, y$ thỏa mãn $x^2 = 9$ và $\\sqrt{x} \\cdot \\sqrt{x} = x$."  # x ≥ 0: x = 3
    assert notes(radical, "Ta có $(x-3)y = xy-3y = 2xy-6y$.") == []
    (check,) = found(radical, "Ta có $(x-3)y = xy-3y = xy-2y$.")
    assert point(check)["x"] == 3


def test_a_guard_whose_letter_disappears_after_simplification_is_still_searched_and_checked() -> None:
    (check,) = found("Cho các số thực $y, z$.", "Ta có $\\frac{(z-1)y}{z-1} = y = 2y$.")
    p = point(check)
    assert "z" in p and p["z"] != 1 and p["y"] != 0  # z is assigned although neither side contains it
    assert any("z - 1 \\ne 0" in v for v in check.search["verified"])


def test_an_unrepresentable_domain_is_unsupported_not_ignored() -> None:
    # a variable exponent: its real domain is not represented, so no counterexample may be claimed
    analysis = eq.analyse("Cho các số thực dương $x, y, n$ thỏa mãn $x^{n} = 4$.",
                          solution("Ta có $(x+2)y = xy+2y = 2xy+4y$."))
    assert eq.examiner_notes(analysis) == []
    assert all(c.search["outcome"] == "incomplete" for c in analysis.checks if c.search)


# --- stated integer domains -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("problem", [
    CASE_B,
    "Cho hai số $x,y$ thỏa mãn\n$$2x^2-5x+2=0$$\nvà đều là số nguyên.",  # the qualifier on its own line
    "Cho $x, y \\in \\mathbb{Z}$ thỏa mãn $2x^2-5x+2=0$.",  # an explicit membership
    "Cho các số $x, y$ nguyên thỏa mãn $2x^2-5x+2=0$.",  # next to the letter list
    "Cho các số nguyên $x, y$ thỏa mãn $2x^2-5x+2=0$.",
])
def test_stated_integer_domains_exclude_one_half(problem: str) -> None:
    assert notes(problem, STEP_B) == []


def test_a_trailing_qualifier_in_the_solution_restricts_the_claim_before_it() -> None:
    problem = "Cho các số thực $x, y$ thỏa mãn $2x^2-5x+2=0$."
    (check,) = found(problem, STEP_B)  # x = 1/2 IS allowed by this problem: a genuine counterexample
    assert point(check)["x"] == sp.Rational(1, 2)
    assert notes(problem, "Ta có $(2x-4)y = 2xy-4y = 4xy-8y$ với $x$ nguyên.") == []


def test_a_solution_asserted_domain_never_strengthens_a_certificate() -> None:
    problem = "Cho số thực $x$ thỏa mãn $2x^2-5x+2=0$. Tính $T = 2x^2 + x$."
    trusted = "Cho số nguyên $x$ thỏa mãn $2x^2-5x+2=0$. Tính $T = 2x^2 + x$."
    steps = ("Ta có $T = 2x^2 + x = 5x - 2 + x = 6x - 2 = 1$.",)
    # "= 1" holds at x = 1/2 and fails at x = 2: refuted only where the PROBLEM excludes 1/2
    assert any("6x - 2 = 1" in n for n in notes(trusted, *steps))
    assert not any("6x - 2 = 1" in n for n in notes(problem, *steps))
    asserted = ("Vì $x$ là số nguyên nên ta xét tiếp.", *steps)
    assert not any("6x - 2 = 1" in n for n in notes(problem, *asserted))  # the solution's own claim: not trusted


@pytest.mark.parametrize("problem", [
    "Cho hai số $x,y$ thỏa mãn $2x^2-5x+2=0$, trong đó có một số là số nguyên.",  # scope unresolved
    "Cho $x, y$ thỏa mãn $2x^2-5x+2=0$ và $x$ là số nguyên tố.",  # a qualifier not represented
    "Cho hai số $x,y$ thỏa mãn $2x^2-5x+2=0$ và $x+y$ chẵn.",
])
def test_unresolved_or_unsupported_qualifiers_are_inconclusive(problem: str) -> None:
    analysis = eq.analyse(problem, solution(STEP_B))
    assert eq.examiner_notes(analysis) == []
    assert all(c.search["outcome"] == "incomplete" for c in analysis.checks if c.search)


def test_a_case_domain_does_not_widen_but_only_narrows() -> None:
    # the case's integer domain is applied conservatively (it only removes candidate points); outside the case the
    # problem's real domain still gives the genuine counterexample at x = 1/2 in another part
    problem = "Cho các số thực $x, y$ thỏa mãn $2x^2-5x+2=0$."
    sol = solution(parts=[("a)", ["Với $x$ nguyên: $(2x-4)y = 2xy-4y = 4xy-8y$."], "Vậy."),
                          ("b)", [STEP_B], "Vậy.")])
    reported = [c for c in eq.analyse(problem, sol).checks if c.reportable]
    assert [c.part for c in reported] == ["b)"] and point(reported[0])["x"] == sp.Rational(1, 2)
