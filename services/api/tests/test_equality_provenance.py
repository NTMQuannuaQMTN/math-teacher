"""Premise provenance and exact constrained counterexamples in the equality checker (2026-12-01).

Every solution here is written for the test except G8, the captured first-attempt output of the 2026-12-01 fresh
evaluation (tests/fixtures/provenance_2026_12_01/g8_captured.json), used as a REGRESSION case only.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import pytest
import sympy as sp

from app.solvers.schemas import ModelSolution
from app.tools import sandbox
from app.verification import equality_claims as eq

from .test_equality_claims import reported, solution

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "provenance_2026_12_01" / "g8_captured.json"
G8 = json.loads(FIXTURE.read_text(encoding="utf-8"))
G8_PROBLEM = G8["problem_text"]


def g8(*steps: str) -> ModelSolution:
    return solution(*steps, final="Vậy $Q = 1$.")


def checks(problem: str, sol: ModelSolution) -> list[eq.LinkCheck]:
    return eq.analyse(problem, sol).checks


# --- G8 ---------------------------------------------------------------------------------------------------------------

def test_g8_captured_steps_3_and_4_are_refuted_by_a_verified_counterexample() -> None:
    analysis = eq.analyse(G8_PROBLEM, ModelSolution.model_validate(G8["solution"]))
    found = [c for c in analysis.checks if c.reportable]
    assert [(c.step, c.claim.rstrip(".")) for c in found] == [
        (3, "ab+bc+ca+b^2 = b(a+b) + c(b+c)"), (3, "b(a+b) + c(b+c) = (a+b)(b+c)"),
        (4, "ab+bc+ca+c^2 = a(c+a) + b(b+c)"), (4, "a(c+a) + b(b+c) = (c+a)(b+c)")]
    for check in found:
        assert (check.outcome, check.certified, check.conditional) == ("refuted", True, False)
        assert check.detail == "counterexample satisfying every stated condition"
        assert [p["source"] for p in check.premises] == ["hypothesis"]  # only the genuine hypothesis
        assert check.search is not None and check.search["outcome"] == "found"
        point = {k: sp.Rational(v) for k, v in check.search["point"].items()}
        assert point["a"] * point["b"] + point["b"] * point["c"] + point["c"] * point["a"] == 2022
        assert all(v > 0 for v in point.values())
    notes = eq.examiner_notes(analysis)
    assert len(notes) == 4 and all("không cho biết đáp số đúng hay sai" in n for n in notes)
    # the false step-3 link is never stored as a premise: the correct steps 2 and 5 stay confirmed
    assert {c.outcome for c in analysis.checks if c.step in (2, 5)} <= {"confirmed"}


def test_g8_independent_witness_is_verified_exactly() -> None:
    a, b, c = sp.symbols("Va Vb Vc")
    hypothesis = eq._Fact(sp.expand(a * b + b * c + c * a - 2022), "$ab+bc+ca = 2022$ (đề bài)", False,
                          "hypothesis", a * b + b * c + c * a, sp.Integer(2022))
    positive = [eq._Restriction(v, ">", f"${v} > 0$", "domain") for v in (a, b, c)]
    lhs, rhs = a * b + b * c + c * a + b ** 2, b * (a + b) + c * (b + c)
    point = {a: sp.Integer(1), b: sp.Integer(288), c: sp.Integer(6)}
    ok, shown, left, right = eq._verify_point(point, lhs, rhs, [hypothesis], positive, set())
    assert ok and (left, right) == (84966, 84996) and len(shown) == 4
    # the corrected factorization is an identity: no point can separate it
    corrected = b * (a + b) + c * (a + b)
    assert eq._verify_point(point, lhs, corrected, [hypothesis], positive, set())[0] is False


def test_g8_corrected_steps_give_no_note() -> None:
    sol = g8("Thay $2022 = ab+bc+ca$: $2022 + a^2 = ab+bc+ca+a^2 = a(a+b) + c(a+b) = (a+b)(a+c)$.",
             "Tương tự $2022 + b^2 = ab+bc+ca+b^2 = b(a+b) + c(a+b) = (a+b)(b+c)$.",
             "Và $2022 + c^2 = ab+bc+ca+c^2 = c(c+a) + b(c+a) = (c+a)(b+c)$.")
    analysis = eq.analyse(G8_PROBLEM, sol)
    assert eq.examiner_notes(analysis) == []
    assert {c.outcome for c in analysis.checks} <= {"confirmed"}


# --- provenance -------------------------------------------------------------------------------------------------------

PROBLEM_AB = "Cho các số thực $a, b$ thỏa mãn $a + b = 2$. Tính $a^3 + b^3$."


def test_an_unchecked_assertion_is_an_unverified_premise_and_what_relies_on_it_is_conditional() -> None:
    sol = solution("Ta có $ab = 3$.",  # false (not implied); a two-member value: not reported, but never trusted
                   "Do đó $a^3 + b^3 = (a+b)^3 - 3ab(a+b) = 8 - 18 = -10$.")
    found = checks(PROBLEM_AB, sol)
    relying = [c for c in found if c.step == 2 and c.outcome in ("confirmed", "conditional")]
    assert relying and all(c.outcome == "conditional" for c in relying if c.premises)
    assert any(p["source"] == "assertion" and not p["trusted"] for c in relying for p in c.premises)
    # a refutation that needs the unverified statement is worded as a contradiction with it, never as "SAI"
    wrong = solution("Ta có $ab = 3$.", "Do đó $a^3 + b^3 = (a+b)^3 - 3ab(a+b) = 8 - 18 = -11$.")
    notes = eq.examiner_notes(eq.analyse(PROBLEM_AB, wrong))
    assert any("8 - 18 = -11" in n and "là SAI" in n for n in notes)  # numbers only: certain anyway
    # (2026-12-01) a conditional refutation needs a real witness of its premises too: a + b = 2 with ab = 3 has none
    # (t² − 2t + 3 has no real root), so that version is suppressed; ab = −3 (a, b = 3, −1) keeps its note
    vacuous = solution("Ta có $ab = 3$.", "Do đó $a^3 + b^3 = (a+b)^3 - 3ab(a+b) = -11$.")
    assert [c for c in eq.analyse(PROBLEM_AB, vacuous).checks if c.reportable] == []
    conditional = solution("Ta có $ab = -3$.", "Do đó $a^3 + b^3 = (a+b)^3 - 3ab(a+b) = 25$.")
    (check,) = [c for c in eq.analyse(PROBLEM_AB, conditional).checks if c.reportable]
    assert check.conditional and "mâu thuẫn với các đẳng thức chính lời giải đã viết" in eq._note(check)
    assert check.search is not None and check.search["outcome"] == "found"


def test_a_restated_assertion_never_certifies_itself() -> None:
    sol = solution("Ta có $ab = 3$.", "Kiểm tra lại: $ab = 3$.", "Vậy $ab = 3$ và $(a+b)^2 - 2ab = a^2 + b^2$.")
    found = checks(PROBLEM_AB, sol)
    restated = [c for c in found if c.claim == "ab = 3" and c.step in (2, 3)]
    assert restated and all(c.outcome != "confirmed" for c in restated)
    assert all(c.outcome == "conditional" for c in restated if c.premises)


def test_circular_assertions_stay_conditional() -> None:
    # x and y each "follow" from the other; neither is ever trusted
    problem = "Cho các số thực $x, y$. Tính $x + y$."
    sol = solution("Ta có $x = 2y$.", "Suy ra $y = \\frac{x}{2}$.", "Do đó $x + y = 2y + y = 3y$.")
    found = checks(problem, sol)
    assert all(c.outcome != "confirmed" or not any(p["source"] == "assertion" for p in c.premises) for c in found)
    assert any(c.outcome == "conditional" for c in found)


def test_a_true_equality_under_a_nonlinear_hypothesis_is_confirmed_and_never_refuted() -> None:
    problem = "Cho các số thực dương $x, y$ thỏa mãn $xy = 1$. Tính $T = x^2y^2 + x$."
    sol = solution("Ta có $T = x^2y^2 + x = (xy)^2 + x = 1 + x$.")
    analysis = eq.analyse(problem, sol)
    assert eq.examiner_notes(analysis) == []
    assert all(c.outcome == "confirmed" for c in analysis.checks)


# --- cases, goals, trials, abandoned arguments ------------------------------------------------------------------------

def test_a_case_holds_in_its_step_and_does_not_leak() -> None:
    problem = "Cho số thực $x$. Tính $x^2 + 1$."
    inside = solution("Với $x = 2$ thì $x^2 + 1 = 4 + 1 = 2x + 1$.")
    assert reported(problem, inside) == []  # true in the case x = 2
    leaked = solution("Với $x = 2$ thì $x^2 + 1 = 5$.", "Ta có $x^2 + 1 = x^2 - x + x + 1 = 2x + 1$.")
    (check,) = reported(problem, leaked)  # step 2: no case is active any more
    assert check.step == 2 and check.witness == {"x": "3"}  # the counterexample is NOT the old case x = 2


@pytest.mark.parametrize("steps", [
    ["Ta cần chứng minh: $ab+bc+ca+b^2 = b(a+b) + c(b+c)$."],  # a goal
    ["Thử $c = a$: $ab+bc+ca+b^2 = b(a+b) + c(b+c)$."],  # a trial: true at it, the trial never becomes universal
    ["Giả sử $ab+bc+ca+b^2 = b(a+b) + c(b+c)$, khi đó $c = a$, vô lý."],  # a contradiction argument
    ["Nếu viết $ab+bc+ca+b^2 = b(a+b) + c(b+c)$ thì không đúng, ta làm lại."],  # retracted
])
def test_goals_trials_and_abandoned_arguments_are_not_refuted(steps: list[str]) -> None:
    assert reported(G8_PROBLEM, g8(*steps)) == []


# --- what a candidate point must satisfy ------------------------------------------------------------------------------

def test_points_violating_a_restriction_denominator_or_radicand_are_rejected() -> None:
    x = sp.Symbol("Vx")
    lhs, rhs = 1 / (x - 2) + 1, x / (x - 2)
    at = {x: sp.Integer(2)}
    assert eq._verify_point(at, lhs, rhs, [], [], set())[0] is False  # denominator zero
    positive = [eq._Restriction(x - 5, ">", "$x > 5$", "hypothesis")]
    assert eq._verify_point({x: sp.Integer(3)}, x ** 2, x + 1, [], positive, set())[0] is False
    assert eq._verify_point({x: sp.Integer(-4)}, sp.sqrt(x), sp.Integer(1), [], [], set())[0] is False  # √ of < 0
    assert eq._verify_point({x: sp.Rational(1, 2)}, x, x + 1, [], [], {"Vx"})[0] is False  # not an integer
    assert eq._verify_point({x: sp.Integer(3)}, x ** 2, x + 1, [], [], set())[0] is True


def test_the_search_respects_stated_inequalities_and_denominators() -> None:
    (check,) = reported("Cho số thực $x$ thỏa mãn $x > 6$. Rút gọn $(x+1)^2 - 2x$.",
                        solution("Ta có $(x+1)^2 - 2x = x^2 + 2x + 1 - 2x = x^2 + x + 1$."))
    assert check.outcome == "refuted" and check.witness == {"x": "7"}  # 2, 3, 5, … violate x > 6
    (check,) = reported("Cho số thực $x \\ne 2$. Rút gọn $\\frac{1}{x-2} + 1$.",
                        solution("Ta có $\\frac{1}{x-2} + 1 = \\frac{x-1}{x-2} = \\frac{x}{x-2}$."))
    assert check.witness == {"x": "3"}  # x = 2 is excluded twice: by the restriction and the denominator


def test_exact_rational_witnesses() -> None:
    (check,) = reported("Cho các số thực dương $a, b$ thỏa mãn $2a + 3b = 7$. Tính $a + b$.",
                        solution("Ta có $a + b = \\frac{7 - 3b}{2} + b = \\frac{7 - b}{2} = \\frac{7 + b}{2}$."))
    assert check.outcome == "refuted" and all("/" in v or v.isdigit() for v in check.search["point"].values())
    point = {k: sp.Rational(v) for k, v in check.search["point"].items()}
    assert 2 * point["a"] + 3 * point["b"] == 7 and point["a"] > 0 and point["b"] > 0


# --- incomplete coverage, no witness, limits --------------------------------------------------------------------------

@pytest.mark.parametrize("problem", [
    "Cho các số nguyên tố $a, b, c$ thỏa mãn $ab+bc+ca=2022$. Tính $Q$.",  # an unread qualifier
    "Cho $a, b, c$ thỏa mãn $ab+bc+ca=2022$ và $a > |b|$. Tính $Q$.",  # an unreadable restriction
    "Cho $a, b, c$ thỏa mãn $ab+bc+ca=2022$ và $a \\equiv 1 \\pmod{3}$. Tính $Q$.",  # a congruence
    "Cho $a, b, c$ thỏa mãn $ab+bc+ca=2022$ hoặc $a > b$. Tính $Q$.",  # alternatives
])
def test_incompletely_read_constraints_withhold_the_counterexample(problem: str) -> None:
    analysis = eq.analyse(problem, g8("Ta có $2022 + b^2 = ab+bc+ca+b^2 = b(a+b) + c(b+c)$."))
    assert eq.examiner_notes(analysis) == []
    searches = [c.search for c in analysis.checks if c.search]
    assert searches and all(s["outcome"] == "incomplete" for s in searches)


def test_a_letter_defined_through_an_equation_under_discussion_is_not_searched() -> None:
    problem = "Tìm các số nguyên tố $p, q$ để $pq + p + 4$ là số chính phương."
    sol = solution("Gọi $x$ là số nguyên dương sao cho $pq + p + 4 = x^2$.",
                   "Khi đó $x^2 = pq + p + 4 = p(q+1) + 4$.")
    assert reported(problem, sol) == []


def test_a_chain_naming_a_mentioned_letter_is_never_searched() -> None:
    # corpus 171bb52de15b0c28 step 7 (2026-12-01 review): Δ is mentioned, then named by the chain; only k's stated
    # range kept the first version of the search from a false "counterexample" against this definition
    problem = "Cho số thực $k$ với $k \\ge 0$."
    sol = solution("Tính biệt thức $\\Delta$ của phương trình: $\\Delta = (-199)^2 + 8k = 39601 + 8k$.")
    analysis = eq.analyse(problem, sol)
    assert eq.examiner_notes(analysis) == []
    (first,) = [c for c in analysis.checks if c.claim.startswith("\\Delta")]
    assert first.search is None and "names a letter" in (first.why_not_reported or "")


def test_no_witness_on_the_grid_is_inconclusive_not_confirmed() -> None:
    # a² + b² = 3 has no rational point: nothing can be verified exactly, so nothing is claimed either way
    analysis = eq.analyse("Cho các số thực $a, b$ thỏa mãn $a^2 + b^2 = 3$. Tính $(a+b)^2$.",
                          solution("Ta có $(a+b)^2 = a^2 + 2ab + b^2 = 3 + 2ab = 3 + ab$."))
    (check,) = [c for c in analysis.checks if c.search]
    assert check.search["outcome"] == "none" and not check.reportable and check.outcome != "confirmed"


def test_the_search_refuses_beyond_its_bounds() -> None:
    problem = "Cho các số thực $a, b, c, d, e, f, g$. Rút gọn."
    analysis = eq.analyse(problem, solution("Ta có $a+b+c+d+e+f+g = (a+b) + (c+d) + (e+f) + g = a+b+c+d+e+f$."))
    (check,) = [c for c in analysis.checks if c.search]
    assert check.search["outcome"] == "limit" and not check.reportable


async def test_a_timeout_keeps_the_completed_counterexample(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sandbox.STREAMS, "equality_analysis", "tests.equality_slow_targets:counterexample_then_spin")
    analysis = await eq.analyse_bounded(G8_PROBLEM, ModelSolution.model_validate(G8["solution"]),
                                        deadline_seconds=3.0)
    assert analysis.status == "timeout"
    assert [c.search["outcome"] for c in analysis.checks if c.search] == ["found"]  # completed evidence kept
    notes = eq.examiner_notes(analysis)
    assert notes[0].startswith("Bước 3: phép biến đổi") and "CHƯA" in notes[-1]


async def test_cancelling_the_analysis_kills_its_child(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sandbox.STREAMS, "equality_analysis", "tests.equality_slow_targets:counterexample_then_spin")
    task = asyncio.create_task(eq.analyse_bounded(G8_PROBLEM, ModelSolution.model_validate(G8["solution"]),
                                                  deadline_seconds=60))
    for _ in range(500):
        await asyncio.sleep(0.01)
        if sandbox._running:
            break
    (pid,) = sandbox._running
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
        await asyncio.sleep(0.01)
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    assert sandbox._running == set()


async def test_the_bounded_analysis_carries_provenance_and_certificates() -> None:
    sol = ModelSolution.model_validate(G8["solution"])
    local, bounded = eq.analyse(G8_PROBLEM, sol), await eq.analyse_bounded(G8_PROBLEM, sol)
    assert bounded.status == "complete" and bounded.checks == local.checks
    assert eq.examiner_notes(bounded) == eq.examiner_notes(local)


# --- notes stay notes -------------------------------------------------------------------------------------------------

def test_a_note_never_upgrades_or_downgrades_verification_or_acceptance() -> None:
    from app.verification import acceptance

    sol = ModelSolution.model_validate(G8["solution"])
    analysis = eq.analyse(G8_PROBLEM, sol)
    assert eq.examiner_notes(analysis)  # notes exist …
    assert not hasattr(eq, "defects") and "equality_claims" not in Path(acceptance.__file__).read_text()
    decision = acceptance.assess(solution=sol, status="PARTIALLY_VERIFIED", verdicts=[], evidence=[], critique=None,
                                 reviewed_digest=None, defects=[])
    assert decision.reason == "accepted" and decision.attempt_status == "PARTIALLY_VERIFIED"  # … and change nothing
