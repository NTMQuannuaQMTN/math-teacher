"""The deterministic equality checker (app/verification/equality_claims.py) and its examiner-note wiring.

Every solution here is written for the test; none comes from a benchmark or a saved lesson.
"""

from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.agents.critic import CRITIC_SYSTEM, Critique, critic_user, critique_solution
from app.providers.gateway import CallContext
from app.solvers.schemas import ModelSolution
from app.tools import sandbox
from app.verification import equality_claims as eq
from app.verification import modular_claims

API = Path(__file__).resolve().parents[1]


def solution(*steps: str, final: str = "Vậy ta có kết quả.", parts: list[tuple[str, list[str], str]] | None = None
             ) -> ModelSolution:
    blocks = parts or [("", list(steps), final)]
    return ModelSolution.model_validate({
        "solved": True, "unsolved_reason_vi": None, "approach_vi": "Biến đổi.", "techniques": [],
        "parts": [{"label": label, "answer_kind": "value", "final_answer_latex": answer,
                   "machine_answer": {"solutions": None, "value": "1", "point": None}, "steps": body}
                  for label, body, answer in blocks]})


def reported(problem: str, sol: ModelSolution) -> list[eq.LinkCheck]:
    return [c for c in eq.analyse(problem, sol).checks if c.reportable]


VIET_PROBLEM = ("Cho phương trình $2x^2-7x+4=0$ có hai nghiệm phân biệt $x_1,x_2$. Không giải phương trình, hãy tính "
                "giá trị của biểu thức $A=x_1(3x_2+x_1)+x_2^2$.")
VIET_STEPS = [
    "Phương trình có $\\Delta = 49 - 32 = 17 > 0$ nên có hai nghiệm phân biệt.",
    "Theo định lí Vi-ét: $\\begin{cases} x_1 + x_2 = \\frac{7}{2} \\\\ x_1x_2 = 2 \\end{cases}$",
]


# --- reading members ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("tex", "expected"), [
    ("3x_1x_2", "3*x1*x2"),
    ("\\left(\\frac{7}{2}\\right)^2", "49/4"),
    ("2 \\cdot 2 + (x+1)(x-1)", "x**2 + 3"),
    ("\\sqrt[3]{8} + \\sqrt{9}", "5"),
    ("x^{10} - x^2", "x**10 - x**2"),
])
def test_members_are_read_exactly(tex: str, expected: str) -> None:
    value = eq._expression(eq._lexer(tex, {}).read())
    names = {f"x{i}": eq.sp.Symbol(f"Vx_{i}") for i in (1, 2)} | {"x": eq.sp.Symbol("Vx")}
    assert eq.sp.simplify(value - eq.sp.sympify(expected, locals=names)) == 0


@pytest.mark.parametrize("tex", [
    "2,5", "1.000 + 1", "2.3", "\\overline{ab}", "AB + 1", "|x|", "f(x) + 1", "\\max(a, b)", "x^23", "n!",
    "\\widehat{ABC}", "90^\\circ", "x'", "\\sum_{i=1}^n i", "__import__('os')", "x \\pm 1", "",
])
def test_unreadable_members_are_refused_not_guessed(tex: str) -> None:
    with pytest.raises(eq.Unreadable):
        eq._expression(eq._lexer(tex, {}).read())


def test_chains_split_rows_and_relations_and_keep_aligned_continuations() -> None:
    chains, skipped = eq._chains("\\begin{aligned} A &= (x+1)^2 \\\\ &= x^2 + 2x + 1 \\end{aligned}")
    assert [[m.strip() for m in c.members] for c in chains] == [["A", "(x+1)^2", "x^2 + 2x + 1"]] and skipped == 0
    chains, _ = eq._chains("\\Delta = 49 - 32 = 17 > 0")
    assert [m.strip() for m in chains[0].members] == ["\\Delta", "49 - 32", "17"]
    chains, _ = eq._chains("m=1, n=35 \\Rightarrow x = 1+35=36")
    assert [(c.premise, c.consequence) for c in chains] == [(True, False), (True, False), (False, True)]
    assert eq._chains("x \\equiv 2 \\pmod{3}")[1] == 1  # congruences are modular_claims.py's
    assert [[m.strip() for m in c.members] for c in eq._chains("y = 2,25")[0]] == [["y", "2,25"]]  # not split


# --- certain refutations ----------------------------------------------------------------------------------------------

WRONG_VIET = solution(*VIET_STEPS,
                      "$A = 3x_1x_2 + (x_1^2 + 2x_1x_2 + x_2^2) - x_1x_2 = 2x_1x_2 + (x_1 + x_2)^2$.",
                      "Thay vào: $A = 2 \\cdot 2 + \\left(\\frac{7}{2}\\right)^2 = \\frac{65}{4}$.",
                      final="Vậy $A = \\frac{65}{4}$.")


def test_vieta_contradictions_are_found_but_withheld_while_the_roots_are_unread() -> None:
    # The step-3, step-4 and final values contradict the solution's own step-2 values (57/4, not 65/4). Those values
    # are unproved assertions, and x₁, x₂ are roots of the problem's equation — a condition this module does not read.
    # Since 2026-12-01 a CONDITIONAL finding meets the same witness standard as any other (unread conditions
    # included), so it is kept in the diagnostics only and never reaches the examiner.
    analysis = eq.analyse(VIET_PROBLEM, WRONG_VIET)
    assert eq.examiner_notes(analysis) == []
    (check,) = [c for c in analysis.checks if c.detail.startswith("constant difference given the stated facts")]
    assert (check.step, check.outcome, check.conditional, check.left_value, check.right_value) == (
        3, "inconclusive", True, "\\frac{57}{4}", "\\frac{65}{4}")
    assert {p["source"] for p in check.premises} == {"assertion"} and not check.reportable
    assert check.search["outcome"] == "incomplete" and "x_1" in check.search["detail"]
    assert "NOT validated against every applicable problem condition" in check.search["observation"]
    assert check.witness == {}  # no point is ever presented as satisfying every condition
    # the withheld step-3 equality stays an UNVERIFIED premise (the established rule); with the step-2 values it makes
    # the facts contradictory, so step 4 and the final answer stay undecided as well — never reported
    later = [c for c in analysis.checks if c.step in (4, None) and c.claim.startswith("A = ")]
    assert [(c.step, c.outcome, c.detail, c.conditional) for c in later] == [
        (4, "inconclusive", "contradictory facts", True), (None, "inconclusive", "contradictory facts", True)]


def test_a_conditional_contradiction_with_a_valid_witness_keeps_its_conditional_note() -> None:
    # The same lesson with x₁, x₂ as plain real numbers: nothing unread, so the premises' exact witness counts.
    problem = "Cho các số thực $x_1, x_2$. Tính $A=x_1(3x_2+x_1)+x_2^2$."
    found = reported(problem, WRONG_VIET)
    assert [(c.step, c.certified, c.conditional) for c in found] == [(3, True, True), (4, True, True),
                                                                    (None, True, True)]
    notes = eq.examiner_notes(eq.analyse(problem, WRONG_VIET))
    assert len(notes) == 3 and notes[0].startswith("Bước 3: đẳng thức $A = 3x_1x_2")
    assert "mâu thuẫn với các đẳng thức chính lời giải đã viết" in notes[0] and "là SAI" not in notes[0]
    assert "$x_1 + x_2 = \\frac{7}{2}$ (bước 2)" in notes[0] and "$x_1 x_2 = 2$ (bước 2)" in notes[0]
    assert "Nếu các đẳng thức đó đúng thì bước này sai." in notes[0]
    assert "Ví dụ đã kiểm tra chính xác" in notes[0] and "\\sqrt{17}" in notes[0]  # x₁, x₂ = (7 ∓ √17)/4
    assert notes[2].startswith("Đáp số: đẳng thức $A = \\frac{65}{4}$ mâu thuẫn")


def test_the_correct_derivation_gives_no_note() -> None:
    sol = solution(*VIET_STEPS,
                   "$A = 3x_1x_2 + (x_1^2 + 2x_1x_2 + x_2^2) - 2x_1x_2 = x_1x_2 + (x_1 + x_2)^2$.",
                   "Thay vào: $A = 2 + \\left(\\frac{7}{2}\\right)^2 = \\frac{57}{4}$.",
                   final="Vậy $A = \\frac{57}{4}$.")
    analysis = eq.analyse(VIET_PROBLEM, sol)
    assert eq.examiner_notes(analysis) == []
    # true given the step-2 values: only CONDITIONAL, since those values are the solution's unverified statements
    checked = [c for c in analysis.checks if c.step in (3, 4, None)]
    assert {c.outcome for c in checked} <= {"confirmed", "conditional"}
    assert all(any(p["source"] == "assertion" for p in c.premises) for c in checked if c.outcome == "conditional")


def test_false_arithmetic_is_refuted_and_true_arithmetic_is_not() -> None:
    found = reported("Tính $S$.", solution("Ta có $S = 8 - 12 + 6 + 1 = 2$.", "Do đó $49 - 32 = 18$."))
    assert [(c.step, c.kind, c.claim) for c in found] == [(1, "numeric", "8 - 12 + 6 + 1 = 2"),
                                                          (2, "numeric", "49 - 32 = 18")]
    assert reported("Tính $S$.", solution("Ta có $S = 8 - 12 + 6 + 1 = 3$ và $\\sqrt{50} = 5\\sqrt{2}$.")) == []


def test_a_non_identity_is_checked_at_the_problems_equation_under_both_readings() -> None:
    problem = "Giải phương trình $x^2 - 5x + 6 = 0$."
    (check,) = reported(problem, solution("Ta có $x^2 - 5x + 6 = (x + 2)(x + 3)$.", "Do đó $x = 2$ hoặc $x = 3$."))
    assert check.detail.startswith("not an identity, and false at every solution")
    assert "không phải hằng đẳng thức" in eq.examiner_notes(eq.analyse(problem, solution(
        "Ta có $x^2 - 5x + 6 = (x + 2)(x + 3)$.")))[0]
    assert reported(problem, solution("Ta có $x^2 - 5x + 6 = (x - 2)(x - 3)$.")) == []
    # true at the roots although not an identity: the solution may use the equation — never reported
    uses_root = solution("Vì $x$ là nghiệm nên $x^2 = 5x - 6$, suy ra $x^3 = x \\cdot x^2 = 5x^2 - 6x$.")
    assert reported(problem, uses_root) == []


def test_hypotheses_of_the_problem_are_used() -> None:
    problem = "Cho $a + b + c = 0$. Chứng minh rằng $a^3 + b^3 + c^3 = 3abc$."
    sol = solution("Ta có $a^3 + b^3 + c^3 - 3abc = (a+b+c)(a^2+b^2+c^2-ab-bc-ca) = 0$.")
    analysis = eq.analyse(problem, sol)
    assert eq.examiner_notes(analysis) == [] and analysis.checks[-1].detail == "given the stated facts"


# --- non-identities without a certificate -----------------------------------------------------------------------------

def test_an_unconstrained_false_expansion_in_a_transformation_is_reported_with_a_witness() -> None:
    problem = "Rút gọn biểu thức $P = (x+1)^2 - x^2$."
    (check,) = reported(problem, solution("Ta có $P = (x+1)^2 - x^2 = x^2 + 1 - x^2 = 1$."))
    assert (check.outcome, check.certified, check.difference) == ("not_identity", False, "2 x")
    assert check.witness == {"x": "2"} and (check.left_value, check.right_value) == ("5", "1")
    note = eq.examiner_notes(eq.analyse(problem, solution("Ta có $P = (x+1)^2 - x^2 = x^2 + 1 - x^2 = 1$.")))[0]
    assert "không phải là hằng đẳng thức" in note and "$x = 2$" in note


def test_square_roots_of_a_variable_are_read_as_t_squared() -> None:
    problem = "Cho biểu thức $Q = \\frac{x - 1}{\\sqrt{x} - 1}$ với $x \\ge 0, x \\ne 1$. Rút gọn $Q$."
    assert reported(problem, solution("Ta có $Q = \\frac{x - 1}{\\sqrt{x} - 1} = \\sqrt{x} + 1$.")) == []
    (check,) = reported(problem, solution("Ta có $Q = \\frac{x - 1}{\\sqrt{x} - 1} = \\sqrt{x} - 1$."))
    assert (check.outcome, check.certified, check.difference) == ("refuted", True, "2")  # always differ by 2
    # The problem states x ≥ 0, x ≠ 1 (2026-12-01): a verified counterexample satisfying them, not just "not an
    # identity"; √x runs over squares, so the point and both sides are rational.
    (check,) = reported(problem, solution("Ta có $Q = \\frac{x - 1}{\\sqrt{x} - 1} = x + 1$."))
    assert (check.outcome, check.certified, check.detail) == ("refuted", True,
                                                              "counterexample satisfying every stated condition")
    assert "\\sqrt{x}" in (check.difference or "") and check.witness == {"x": "4"} and check.at_witness == ["3", "5"]
    # the problem's x ≥ 0, x ≠ 1 and (2026-12-01) the claim's own written domain: √x needs x ≥ 0, the denominator √x − 1
    # (and the definition's own domain, a standing hypothesis since the same day)
    assert check.search is not None
    restrictions = check.search["restrictions"]
    assert {r.split(" [")[-1] for r in restrictions} == {"hypothesis]", "claim]"}
    assert {"$x \\ge 0$ (đề bài) [hypothesis]", "$x - 1 \\ne 0$ (đề bài) [hypothesis]",
            "$\\sqrt{x} - 1 \\ne 0$ (đề bài, mẫu số) [hypothesis]"} <= set(restrictions)


@pytest.mark.parametrize(("problem", "steps"), [
    # an equation being solved, not an identity
    ("Giải phương trình $x^2 + 1 = 2x$.",
     ["Ta có $x^2 + 1 = 2x \\Leftrightarrow (x - 1)^2 = 0 \\Leftrightarrow x = 1$."]),
    # a two-member equation in an assertive sentence is not a transformation
    ("Tìm $x$.", ["Ta có $x^2 + 1 = 2x$."]),
    # roots of an equation constrain their letters
    ("Gọi $x_1, x_2$ là hai nghiệm của phương trình $x^2 - 3x + 1 = 0$. Tính $x_1^2 + x_2^2$.",
     ["Ta có $x_1^2 + x_2^2 = (x_1 + x_2)^2 - 2x_1x_2 = 9 - 2 = 7$."]),
    # a case condition holds inside its step
    ("Tính $A = x^2 + 1$.", ["Với $x = 2$ thì $A = 2^2 + 1 = 5$."]),
    ("Tính $A = x^2 + 1$.", ["Thay $x = 3$ vào $A$, ta được $A = 3^2 + 1 = 10$."]),
    # case lines with a premise before ⇒
    ("Tìm $x, y$.", ["Xét các trường hợp:\n- TH1: $m=1, n=35 \\Rightarrow x = 1+35=36, y=35-1=34$.\n"
                     "- TH2: $m=5, n=7 \\Rightarrow x = 5+7=12, y=7-5=2$."]),
    # trial values and the value of a letter
    ("Tìm $a, b, c$.", ["Thử $a = 3, b = 1$.", "Thử bộ khác: $a = 4, b = 1$.", "Chọn $c = 25$.", "Vậy $c = 29$."]),
    # proof by contradiction
    ("Chứng minh.", ["Giả sử $k = 1$. Khi đó $3k^3 + 16 = 3k^3$, suy ra $16 = 0$, vô lý."]),
    # "=" for "≡" in a modular solution
    ("Tìm số dư của $P(107)$ khi chia cho $107$, với $P(x) = 1 + x + x^2$.",
     ["Ta xét theo $\\pmod{107}$.", "$P(107) = 1$."]),
    # a goal announced before a colon is not a claim
    ("Chứng minh.", ["Ta cần chứng minh: $P = (a+b)^2 - 2ab = a^2 + b^2 + ab$."]),
    # a decimal comma is not read as a separator
    ("Tính $y$.", ["$$y = \\frac{27}{12} = 2,25$$"]),
    # a change of variable does not redefine the problem's letters
    ("Cho $a + b = 2$. Tính $a^2 + b^2$.", ["Đặt $a = 1 + t$, $b = 1 - t$.", "Khi đó $a^2 + b^2 = 2 + 2t^2$."]),
])
def test_conditions_cases_trials_and_conventions_are_not_reported(problem: str, steps: list[str]) -> None:
    assert reported(problem, solution(*steps)) == []


def test_a_wrong_case_line_is_still_reported() -> None:
    sol = solution("- TH1: $m=1, n=35 \\Rightarrow x = 1+35=37$.", "- TH2: $m=5, n=7 \\Rightarrow x = 5+7=12$.")
    assert [(c.step, c.claim) for c in reported("Tìm $x$.", sol)] == [(1, "1+35 = 37")]


def test_a_trial_point_that_contradicts_the_hypothesis_is_exploration() -> None:
    problem = "Cho $a + b + c = 6$. Tìm giá trị nhỏ nhất của $P = a^2 + b^2 + c^2$."
    # a labelled check: the values are case conditions, and what follows is computed at them (all true here)
    labelled = eq.analyse(problem, solution("Kiểm tra: $a = 0, b = 1, c = 4$. Khi đó $P = 0 + 1 + 16 = 17$."))
    assert [c for c in labelled.checks if c.reportable] == []
    # values written as if asserted but refuted by the hypothesis (c = 5): the step explores, nothing is reported
    asserted = eq.analyse(problem, solution("Ta có $a = 0$, $b = 1$, $c = 4$ và $c - a = 4$."))
    assert [c for c in asserted.checks if c.reportable] == []
    assert [c.why_not_reported for c in asserted.checks if c.outcome == "refuted"] == [
        "value of a letter", "trial values contradict the stated facts"]


def test_parts_have_separate_definitions_and_facts() -> None:
    sol = solution(parts=[("a)", ["Đặt $t = 2$ và ta có $S = t + 1 = 3$."], "Vậy $S = 3$."),
                          ("b)", ["Ta có $S = 5 + 1 = 6$."], "Vậy $S = 6$.")])
    assert reported("Tính.", sol) == []


# --- bounds, the sandbox and the notes --------------------------------------------------------------------------------

def test_large_inputs_are_bounded() -> None:
    analysis = eq.analyse("Tính.", solution("Ta có $(x+1)^{100} = (x+1)^{100} + 0 = x^{100} + 1$."))
    assert [c.detail for c in analysis.checks] == ["too large", "too large"] and eq.examiner_notes(analysis) == []
    many = " ".join(f"$x + {k} = {k} + x$." for k in range(eq.MAX_LINKS + 20))
    analysis = eq.analyse("Tính.", solution(many))
    assert len(analysis.checks) == eq.MAX_LINKS and analysis.unsupported["link limit"] == 20


async def test_bounded_analysis_matches_the_in_process_one() -> None:
    sol = solution(*VIET_STEPS, "$A = 3x_1x_2 + (x_1^2 + 2x_1x_2 + x_2^2) - x_1x_2$.", "Do đó $49 - 32 = 18$.")
    local, bounded = eq.analyse(VIET_PROBLEM, sol), await eq.analyse_bounded(VIET_PROBLEM, sol)
    assert bounded.status == "complete" and bounded.checks == local.checks
    assert eq.examiner_notes(bounded) == eq.examiner_notes(local) != []


async def test_a_timeout_keeps_completed_checks_and_says_the_rest_is_unchecked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sandbox.STREAMS, "equality_analysis", "tests.equality_slow_targets:refute_then_spin")
    sol = solution("Do đó $49 - 32 = 18$.", "Ta có $x + 1 = 1 + x$.")
    analysis = await eq.analyse_bounded("Tính.", sol, deadline_seconds=1.5)
    assert analysis.status == "timeout" and len(analysis.checks) == 1 and analysis.checks[0].reportable
    notes = eq.examiner_notes(analysis)
    assert notes[0].startswith("Bước 1: đẳng thức $49 - 32 = 18$ là SAI") and "CHƯA" in notes[-1]


def test_notes_are_capped_and_certain_ones_come_first() -> None:
    steps = [f"Ta có ${k} + 1 = {k + 2}$." for k in range(6)]
    notes = eq.examiner_notes(eq.analyse("Tính.", solution(*steps)))
    assert len(notes) == eq.MAX_NOTES and notes[0].startswith("Bước 1:")


# --- wiring: examiner input only, acceptance unchanged ----------------------------------------------------------------

class CapturingGateway:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def structured(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return SimpleNamespace(value=Critique(verdict="correct", issues=[], confidence=0.9), cost_sgd=Decimal("0.001"))


async def test_the_examiner_reads_equality_notes_and_the_rubric_is_unchanged() -> None:
    sol = solution(*VIET_STEPS, "$A = 3x_1x_2 + (x_1^2 + 2x_1x_2 + x_2^2) - x_1x_2$.", "Do đó $49 - 32 = 18$.")
    gateway = CapturingGateway()
    await critique_solution(gateway, CallContext("critique", None, None), VIET_PROBLEM, sol)  # type: ignore[arg-type]
    system, user = gateway.calls[0]["messages"][0].content, gateway.calls[0]["messages"][1].content
    assert system == CRITIC_SYSTEM
    expected = critic_user(VIET_PROBLEM, sol, eq.examiner_notes(eq.analyse(VIET_PROBLEM, sol)))
    # the step-3 contradiction is withheld (unread roots); the certain arithmetic error is what the examiner reads
    assert user == expected and "Bước 4: đẳng thức $49 - 32 = 18$ là SAI" in user and "Bước 3: đẳng thức" not in user


async def test_without_equality_notes_the_examiner_input_is_unchanged() -> None:
    sol = solution("Ta có $x + 1 = 1 + x$.")
    gateway = CapturingGateway()
    await critique_solution(gateway, CallContext("critique", None, None), "Tìm $x$.", sol)  # type: ignore[arg-type]
    claims = await modular_claims.analyse_bounded(sol)
    expected = critic_user("Tìm $x$.", sol, modular_claims.examiner_notes(claims))
    assert gateway.calls[0]["messages"][1].content == expected


def test_equality_results_never_become_defects() -> None:
    assert not hasattr(eq, "defects")
    orchestrator = (API / "app" / "agents" / "orchestrator.py").read_text(encoding="utf-8")
    acceptance = (API / "app" / "verification" / "acceptance.py").read_text(encoding="utf-8")
    assert "equality_claims" not in acceptance
    defects = re.search(r"repeated_steps\(solved\.value\)[^\n]*\n[^\n]*\n", orchestrator)
    assert defects and "equality" not in defects.group(0)
    assert "equalities=equalities" in orchestrator


def test_model_text_is_never_evaluated_as_code() -> None:
    source = (API / "app" / "verification" / "equality_claims.py").read_text(encoding="utf-8")
    assert not re.search(r"(?<![\w.])(eval|exec|sympify|parse_expr|lambdify|compile)\(", source)
