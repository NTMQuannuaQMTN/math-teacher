"""How the equality checker reads the PROBLEM text: hypotheses, definitions, requested conditions, cases and goals,
across colons, semicolons, line breaks and displayed equations (app/verification/equality_claims.py `_problem_role`).

Regression for the 2026-11-30 validation (docs/math-agent/math-teacher-equality-notes-validation.md §3): in
"…thỏa mãn: $x_1^2-x_2^2=4m+4$" the equation after the colon lost its "Tìm" context and became an assumed fact.
The F1 problem text below is that exact (authentic, dev-split) statement; every other text is written for the test.
"""

from __future__ import annotations

import pytest

from app.verification import equality_claims as eq

from .test_equality_claims import reported, solution

F1_PROBLEM = "Tìm $m$ để phương trình $x^2-2x-m=0$ có 2 nghiệm phân biệt thỏa mãn: $x_1^2-x_2^2=4m+4$."


def read(problem: str) -> tuple[eq._Scope, eq.Analysis]:
    analysis = eq.Analysis()
    return eq._Reader(analysis).problem(problem), analysis


def facts(problem: str) -> list[str]:
    return [f.shown.removesuffix(" (đề bài)").strip("$") for f in read(problem)[0].facts]


def equations(problem: str) -> list[str]:
    return [f.shown.removesuffix(" (đề bài)").strip("$") for f in read(problem)[0].equations]


def constrained(problem: str) -> set[str]:
    return {name.removeprefix("V") for name in read(problem)[0].constrained}


# --- the F1 failure ---------------------------------------------------------------------------------------------------

def test_f1_requested_condition_after_a_colon_is_not_an_assumed_fact() -> None:
    scope, analysis = read(F1_PROBLEM)
    assert scope.facts == []
    assert [f.shown for f in scope.equations] == ["$- m + x^{2} - 2 x = 0$ (đề bài)"]  # only the problem's equation
    assert {"x_1", "x_2", "m"} <= constrained(F1_PROBLEM)  # its letters are constrained: nothing is assumed
    assert analysis.unsupported == {"problem: requested condition, not assumed": 1}


def test_f1_requested_condition_cannot_certify_a_refutation() -> None:
    # Read as a fact, the requested condition made this two-member claim a CERTAIN contradiction "with (đề bài)".
    sol = solution("Theo định lí Vi-ét: $x_1 + x_2 = 2$ và $x_1x_2 = -m$.", "Ta có $x_1^2 - x_2^2 = 4m + 5$.")
    analysis = eq.analyse(F1_PROBLEM, sol)
    assert [c for c in analysis.checks if c.reportable] == []
    assert not any("đề bài" in fact for c in analysis.checks for fact in c.facts)


def test_the_same_condition_without_a_colon_is_read_the_same_way() -> None:
    same_sentence = F1_PROBLEM.replace("thỏa mãn: ", "thỏa mãn ")
    for text in (F1_PROBLEM, same_sentence):
        assert facts(text) == [] and equations(text) == ["- m + x^{2} - 2 x = 0"]


# --- "Tìm … sao cho / thỏa mãn:" followed by equations ----------------------------------------------------------------

@pytest.mark.parametrize("problem", [
    "Tìm $x, y$ sao cho:\n$$x + y = 5$$\n$$xy = 6$$",  # displayed equations on their own lines
    "Tìm các số thực $x, y$ thỏa mãn: $x + y = 5$; $xy = 6$.",  # a semicolon list
    "Tìm $x, y$ thoả mãn\n$x + y = 5$ và $xy = 6$.",  # a line break inside the sentence
    "Xác định $x, y$ để: $$x + y = 5, \\quad xy = 6.$$",
])
def test_requested_conditions_stay_requested_across_colons_semicolons_and_line_breaks(problem: str) -> None:
    scope, analysis = read(problem)
    assert scope.facts == [] and scope.equations == ()
    assert {"x", "y"} <= constrained(problem)
    assert analysis.unsupported == {"problem: requested condition, not assumed": 2}


def test_a_full_stop_ends_the_requested_context() -> None:
    problem = "Tìm $x$ thỏa mãn: $x^2 = 4$.\nCho $a + b = 2$."
    assert facts(problem) == ["a + b = 2"]


# --- genuine hypotheses -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize(("problem", "expected"), [
    ("Cho các số thực $a, b, c$ khác $0$ biết rằng:\n$$a + b + c = 0$$\nTính $P = \\frac{a^2}{bc} + \\frac{b^2}{ca}$.",
     ["a + b + c = 0"]),
    ("Cho $x, y$ thỏa mãn: $x + y = 2$; $xy = -3$. Tính $x^2 + y^2$.", ["x + y = 2", "x y = -3"]),
    ("Cho $a + b + c = 0$. Chứng minh rằng $a^3 + b^3 + c^3 = 3abc$.", ["a + b + c = 0"]),
])
def test_genuine_hypotheses_are_facts(problem: str, expected: list[str]) -> None:
    assert facts(problem) == expected


def test_a_hypothesis_after_a_colon_is_used_to_confirm_a_constrained_equality() -> None:
    problem = "Cho các số thực $a, b, c$ biết rằng:\n$$a + b + c = 0$$\nChứng minh rằng $a^3 + b^3 + c^3 = 3abc$."
    sol = solution("Ta có $a^3 + b^3 + c^3 - 3abc = (a+b+c)(a^2+b^2+c^2-ab-bc-ca) = 0$.")
    analysis = eq.analyse(problem, sol)
    assert eq.examiner_notes(analysis) == [] and analysis.checks[-1].detail == "given the stated facts"


# --- definitions after "Đặt / Gọi" ------------------------------------------------------------------------------------

def test_a_definition_after_dat_and_a_colon_is_a_name() -> None:
    problem = "Cho $x > 0$. Đặt:\n$$t = x + \\frac{1}{x}$$\nTính $x^2 + \\frac{1}{x^2}$ theo $t$."
    scope, _ = read(problem)
    assert "Vt" in scope.names and scope.facts == []
    assert reported(problem, solution("Ta có $x^2 + \\frac{1}{x^2} = t^2 - 2$.")) == []
    (check,) = reported(problem, solution("Ta có $x^2 + \\frac{1}{x^2} = t^2 - 1$."))
    assert (check.outcome, check.certified) == ("refuted", True)


def test_a_capital_after_goi_is_a_name_and_a_letter_in_use_is_a_change_of_variable() -> None:
    scope, _ = read("Cho phương trình $x^2 - 3x + 1 = 0$ có hai nghiệm $x_1, x_2$. Gọi $S = x_1^2 + x_2^2$.")
    assert "VS" in scope.names
    # "Đặt $a = 1 + t$" for the problem's a: not a definition; the stipulated relation is a fact, as before
    assert facts("Cho $a + b = 2$. Đặt $a = 1 + t$.") == ["a + b = 2", "a = t + 1"]


# --- case-specific assumptions ----------------------------------------------------------------------------------------

def test_a_case_of_one_part_does_not_reach_the_other_parts() -> None:
    problem = ("Cho phương trình $x^2 - 2mx + m^2 - 1 = 0$.\na) Giải phương trình khi $m = 2$.\n"
               "b) Tìm $m$ để phương trình có hai nghiệm thỏa mãn $x_1 = 3x_2$.")
    scope, analysis = read(problem)
    assert scope.facts == []
    assert [f.shown for f in scope.equations] == ["$m^{2} - 2 m x + x^{2} - 1 = 0$ (đề bài)"]  # not m = 2
    assert analysis.unsupported == {"problem: case condition, not assumed": 1,
                                    "problem: requested condition, not assumed": 1}


@pytest.mark.parametrize("problem", [
    "Cho phương trình $(x^3 + y)(y^3 + x) = 3^z$.\n1) Chứng minh rằng khi $x = y$ thì không có $z$.\n2) Tìm $x, y, z$.",
    "Chứng minh rằng nếu $a + b = 1$ thì $a^2 + b = b^2 + a$.",
    "Cho $a, b$ là các số thực.\na) Tính $a^2 + b^2$.\nb) Cho $a + b = 3$. Tính $a^3 + b^3$.",  # a part's hypothesis
])
def test_case_conditions_are_never_facts_or_equations(problem: str) -> None:
    scope, _ = read(problem)
    assert scope.facts == []
    assert not any("x - y" in f.shown or "a + b" in f.shown for f in scope.equations)


def test_a_wrong_conclusion_under_the_case_is_not_certified_from_the_case() -> None:
    problem = "Chứng minh rằng nếu $a + b = 1$ thì $a^2 + b = b^2 + a$."
    sol = solution("Ta có $a^2 + b - b^2 - a = (a - b)(a + b) - (a - b) = (a - b)(a + b - 1)$.",
                   "Do đó $a^2 + b - b^2 - a = 2$.")
    analysis = eq.analyse(problem, sol)
    assert [c for c in analysis.checks if c.reportable] == []  # "= 2" is wrong, but only the case says so


# --- valid constrained equalities -------------------------------------------------------------------------------------

def test_valid_equalities_under_a_hypothesis_are_confirmed_not_reported() -> None:
    problem = "Cho các số thực $a, b, c$ thỏa mãn $ab + bc + ca = 0$. Tính $P = (a + b + c)^2 - a^2 - b^2 - c^2$."
    sol = solution("Ta có $P = (a + b + c)^2 - a^2 - b^2 - c^2 = 2(ab + bc + ca) = 0$.")
    analysis = eq.analyse(problem, sol)
    assert eq.examiner_notes(analysis) == []
    assert analysis.checks[-1].detail == "given the stated facts"


def test_a_correct_solution_of_the_f1_problem_receives_no_note() -> None:
    sol = solution(
        "Phương trình có $\\Delta' = 1 + m > 0$ khi $m > -1$.",
        "Theo định lí Vi-ét: $x_1 + x_2 = 2$ và $x_1x_2 = -m$.",
        "Ta có $x_1^2 - x_2^2 = (x_1 - x_2)(x_1 + x_2) = 2(x_1 - x_2)$, nên điều kiện trở thành $x_1 - x_2 = 2m + 2$.",
        "Mặt khác $(x_1 - x_2)^2 = (x_1 + x_2)^2 - 4x_1x_2 = 4 + 4m$.",
        "Suy ra $(2m + 2)^2 = 4 + 4m \\Leftrightarrow 4m(m + 1) = 0$, nên $m = 0$ hoặc $m = -1$; đối chiếu $m > -1$ "
        "ta nhận $m = 0$.", final="Vậy $m = 0$.")
    assert eq.examiner_notes(eq.analyse(F1_PROBLEM, sol)) == []


# --- ambiguous statements stay inconclusive ---------------------------------------------------------------------------

@pytest.mark.parametrize("problem", [
    "Tính $A = x^2 + y^2$ biết $x + y = 3$ và $xy = 1$.",  # "biết" inside a goal: given, or asked for?
    "Tìm $m$ biết rằng: $x_1 = 2x_2$.",
])
def test_ambiguous_conditions_inside_a_goal_are_not_assumed(problem: str) -> None:
    scope, analysis = read(problem)
    assert scope.facts == [] and scope.equations == ()
    assert sum(analysis.unsupported.values()) >= 1


def test_an_ambiguous_condition_neither_confirms_nor_refutes_a_value() -> None:
    problem = "Tính $A = x^2 + y^2$ biết $x + y = 3$ và $xy = 1$."
    analysis = eq.analyse(problem, solution("Ta có $A = (x + y)^2 - 2xy = 9 - 2 = 8$."))
    by_claim = {c.claim: c for c in analysis.checks}
    assert by_claim["(x + y)^2 - 2xy = 9 - 2"].outcome == "not_identity"  # x + y = 3 is not assumed
    assert not by_claim["(x + y)^2 - 2xy = 9 - 2"].reportable
    assert [c.claim for c in analysis.checks if c.reportable] == ["9 - 2 = 8"]  # numbers only: certain anyway


# --- values are not definitions in goals, requested conditions and cases ----------------------------------------------

@pytest.mark.parametrize("problem", [
    "Chứng minh rằng $P = 2$.",
    "Tìm $x$ để $Q = 3$.",
    "Tính $x$ khi $R = \\frac{1}{2}$.",
])
def test_a_bare_value_is_not_a_definition_outside_hypotheses(problem: str) -> None:
    assert read(problem)[0].names == {}


def test_an_expression_named_in_a_requested_condition_is_still_defined() -> None:
    assert "VQ" in read("Tìm số nguyên $x$ để $Q = \\frac{x + 1}{x - 2}$ có giá trị nguyên.")[0].names


def test_dividing_by_is_not_a_hypothesis_cue() -> None:
    assert eq._problem_role("Tìm số dư khi chia cho", "") == "case"  # "khi", not "cho", governs
    assert eq._problem_role("Tìm số dư của phép chia cho", "Tìm số dư của phép chia cho") == "goal"


def test_a_problem_number_is_not_a_part() -> None:
    assert facts("Câu 2. Cho $a + b = 7$. Tính $a^2 + b^2$ khi $ab = 1$.") == ["a + b = 7"]
    assert facts("Bài 3: Cho $a + b = 7$.") == ["a + b = 7"]
