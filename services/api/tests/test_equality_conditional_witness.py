"""Conditional fact-dependent refutations meet the SAME witness standard as any other (2026-12-01).

Reproduced exception: with "Cho số thực $x$ thỏa mãn $|x|=2$" (unread), the solution's own "x² = 1" made
"$x^2+1 = 5$" a reported conditional contradiction whose "verified" example x = -1 violates |x| = 2. Every text here is
written for the test.
"""

from __future__ import annotations

from typing import Any

import sympy as sp

from app.verification import acceptance
from app.verification import equality_claims as eq

from .test_equality_claims import solution

ABS_PROBLEM = "Cho số thực $x$ thỏa mãn $|x|=2$."
ABS_STEPS = ("Vì $x^2=1$ nên ta xét tiếp.", "Ta có $x^2+1 = 5$.")
SUM = "Cho hai số thực $x, y$ thỏa mãn $x + y = 4$."
UNRESOLVED = "Cho hai số $x, y$ thỏa mãn $x + y = 4$, trong đó có một số là số nguyên."
PRODUCT_STEPS = ("Vì $xy = 3$ nên ta xét tiếp.", "Ta có $x^2 + y^2 = 11$.")  # 16 - 6 = 10, not 11


def the_check(result: eq.Analysis, claim: str) -> eq.LinkCheck:
    (check,) = [c for c in result.checks if c.claim == claim]
    return check


def assert_withheld_contradiction(check: eq.LinkCheck) -> None:
    """A suppressed conditional contradiction: kept, labelled, never presented as a verified witness."""
    assert (check.outcome, check.certified, check.reportable, check.conditional) == (
        "inconclusive", False, False, True)
    assert check.search is not None and check.search["purpose"] == "witness for a fact-dependent refutation"
    assert check.search["outcome"] == "incomplete"
    assert "NOT validated against every applicable problem condition" in check.search["observation"]
    assert check.witness == {} and check.at_witness is None
    assert check.why_not_reported.startswith("no verified witness")
    assertions = [p for p in check.premises if p["source"] == "assertion"]
    assert assertions and all(not p["trusted"] for p in assertions)  # the solution's statements: never trusted


# 1–2, 8. the exact reproduction, through both public paths ------------------------------------------------------------

async def test_the_reproduction_gives_no_note_and_no_false_witness_on_both_paths() -> None:
    for result in (eq.analyse(ABS_PROBLEM, solution(*ABS_STEPS)),
                   await eq.analyse_bounded(ABS_PROBLEM, solution(*ABS_STEPS))):
        assert result.status == "complete"
        assert eq.examiner_notes(result) == []  # no note, so no "mọi điều kiện đã nêu đều thỏa mãn" claim
        check = the_check(result, "x^2+1 = 5")
        assert check.detail.startswith("constant difference given the stated facts")  # the contradiction is found…
        assert_withheld_contradiction(check)  # … but not validated against |x| = 2


# 3. another unread or unresolved problem condition --------------------------------------------------------------------

def test_a_conditional_finding_under_an_unresolved_qualifier_is_withheld() -> None:
    result = eq.analyse(UNRESOLVED, solution(*PRODUCT_STEPS))
    assert eq.examiner_notes(result) == []
    assert_withheld_contradiction(the_check(result, "x^2 + y^2 = 11"))


# 4. a conditional finding with a valid exact witness keeps its conditional note ---------------------------------------

async def test_a_conditional_finding_with_a_valid_witness_is_kept_and_stays_conditional() -> None:
    result = await eq.analyse_bounded(SUM, solution(*PRODUCT_STEPS))
    check = the_check(result, "x^2 + y^2 = 11")
    assert (check.outcome, check.reportable, check.conditional) == ("refuted", True, True)
    point = {k: sp.Rational(v) for k, v in check.search["point"].items()}
    assert point["x"] + point["y"] == 4 and point["x"] * point["y"] == 3  # premise AND hypothesis hold
    assert "observation" not in check.search and check.search["outcome"] == "found"
    (note,) = eq.examiner_notes(result)
    assert "mâu thuẫn với các đẳng thức chính lời giải đã viết" in note and "là SAI" not in note
    assert "Nếu các đẳng thức đó đúng thì bước này sai." in note and "Ví dụ đã kiểm tra chính xác" in note


# 5. an unconditional, domain-verified genuine error is still reported -------------------------------------------------

def test_an_unconditional_verified_error_is_still_reported() -> None:
    result = eq.analyse("Cho số nguyên $x$ thỏa mãn $2x^2 = 8$.", solution("Ta có $2x^2+1 = x^2+1$."))
    check = the_check(result, "2x^2+1 = x^2+1")
    assert (check.outcome, check.reportable, check.conditional) == ("refuted", True, False)
    (note,) = eq.examiner_notes(result)
    assert "là SAI" in note and "Ví dụ đã kiểm tra chính xác" in note


# 6. a true transformation: no objection -------------------------------------------------------------------------------

def test_a_true_conditional_step_gives_no_note() -> None:
    result = eq.analyse(SUM, solution("Vì $xy = 3$ nên ta xét tiếp.", "Ta có $x^2 + y^2 = 10$."))
    assert eq.examiner_notes(result) == []
    assert the_check(result, "x^2 + y^2 = 10").outcome == "conditional"  # true only if xy = 3: never "confirmed"


# 7. unproved solution restrictions ------------------------------------------------------------------------------------

def test_an_unproved_solution_restriction_neither_strengthens_nor_becomes_trusted() -> None:
    problem = "Cho số thực $x$ thỏa mãn $x^2 = 4$."
    result = eq.analyse(problem, solution("Vì $x > 0$ nên ta xét tiếp.", "Ta có $x^2 + x = 2$."))
    assert eq.examiner_notes(result) == []  # true at x = -2; only the unproved x > 0 would exclude it
    conditional = eq.analyse(problem, solution("Vì $x > 0$ và $x^2 = 1$ nên ta xét tiếp.", "Ta có $x^2 + 1 = 5$."))
    for check in conditional.checks:
        assert all(not p["trusted"] for p in check.premises if p["source"] == "assertion")
        if check.search:
            assert all("[assertion]" in r or "[sentence]" in r or "[hypothesis]" in r or "[domain]" in r
                       or "[claim]" in r for r in check.search["restrictions"])


# 9. notes cannot change verification or acceptance --------------------------------------------------------------------

def test_notes_cannot_change_verification_or_acceptance() -> None:
    sol = solution(*PRODUCT_STEPS)
    assert eq.examiner_notes(eq.analyse(SUM, sol))  # a note exists
    assert not hasattr(eq, "defects")
    kwargs: dict[str, Any] = {"solution": sol, "status": "PARTIALLY_VERIFIED", "verdicts": [], "evidence": [],
                              "critique": None, "reviewed_digest": None, "defects": []}
    decision = acceptance.assess(**kwargs)
    assert (decision.reason, decision.attempt_status) == ("accepted", "PARTIALLY_VERIFIED")
