"""Faithful templates the fabricated-target quarantine (verification.grounding) must NOT quarantine.

REAL records (tests/fixtures/four_topic_replay, the 2026-11-28 live runs): the first formalization of
- run 1 hcm-2025-thuong/2b: "$2x^2-7x+4=0$ có hai nghiệm phân biệt $x_1,x_2$ … tính $A=x_1(3x_2+x_1)+x_2^2$" with
  Vieta's relations x1 + x2 = 7/2, x1·x2 = 2. A = (x1+x2)^2 + x1x2 = 49/4 + 2 = 57/4. The live solver first answered
  10 and the value check refuted it;
- run 2 quangnam-2025-chuyen/6: "các cặp số nguyên $(x;y)$ thỏa mãn $x^2=y^2+140$". (x−y)(x+y) = 140 with both
  factors even: x = ±36, y = ±34 and x = ±12, y = ±2. The live solver first answered (±12, ±10) (144 − 100 = 44)
  and the check refuted it;
- run 6 dongnai-2024-chuyen/4.1: "$\\operatorname{lcm}(x,y)+2\\gcd(x,y)=61$" over positive integers. With d = gcd,
  x = da, y = db: d(ab + 2) = 61 (prime), so d = 1, ab = 59: (1, 59) and (59, 1).
Before the fix all three were quarantined (a missing Vieta rule, a domain on a "(x;y)" tuple not read, gcd/lcm not
read), which removed exactly the checks that caught the wrong answers.
AUTHORED controls (written for these tests, never model output) check each rule both ways; the mathematics is worked by
hand in the comments. The saved true positives stay covered by test_fabricated_targets.py (unchanged).
"""

from __future__ import annotations

from typing import Any

import pytest

from app.providers.gateway import extract_json
from app.solvers.schemas import Formalization, FormalizationReply, ModelSolution
from app.tools.sandbox import run_check
from app.verification import grounding
from app.verification.verdict import drop_invalid_templates, inherit_geometry, verify_solution
from tests.replay import load_run


def recorded(n: int) -> tuple[str, Formalization, list[ModelSolution]]:
    """Problem text, the formalization as the orchestrator keeps it, and every parsed solution of a replay run."""
    run = load_run(n)
    calls = [c for c in run["calls"] if c["outcome"] == "ok"]
    (reply,) = [c for c in calls if c["schema"] == "formalization"][:1]
    parsed, _ = FormalizationReply.model_validate(extract_json(reply["content"])).split()
    assert parsed is not None
    solutions = [ModelSolution.model_validate(extract_json(c["content"])) for c in calls if c["schema"] == "solution"]
    return run["problem_text"], drop_invalid_templates(inherit_geometry(parsed)), solutions


def answer(solution: ModelSolution) -> Any:
    machine = solution.parts[0].machine_answer
    assert machine is not None
    return machine.value or sorted((s["x"], s["y"]) for s in machine.solutions or [])


async def status(form: Formalization, solution: ModelSolution, trust: Any) -> str:
    return (await verify_solution(form, solution, run_check, trust))[2]


# --- 1. the three real runs ------------------------------------------------------------------------------------------

async def test_run1_vieta_relations_are_derived_and_the_wrong_10_is_refuted_again() -> None:
    text, form, solutions = recorded(1)
    trust = grounding.assess(text, form)
    assert trust[""].trusted, trust[""].reasons
    by_answer = {answer(s): s for s in solutions}
    assert set(by_answer) == {"10", "57/4", "65/4"}
    assert await status(form, by_answer["10"], trust) == "INCORRECT"
    assert await status(form, by_answer["65/4"], trust) == "INCORRECT"
    assert await status(form, by_answer["57/4"], trust) == "VERIFIED"


async def test_run2_integer_pairs_named_as_a_tuple_keep_the_check() -> None:
    text, form, solutions = recorded(2)
    trust = grounding.assess(text, form)
    assert trust[""].trusted, trust[""].reasons
    wrong, right = solutions  # the recorded order: (±12, ±10), then the eight correct pairs
    assert answer(right) == sorted((a, b) for a, b0 in (("36", "34"), ("-36", "34"), ("12", "2"), ("-12", "2"))
                                   for b in (b0, "-" + b0))
    assert await status(form, wrong, trust) == "INCORRECT"
    assert await status(form, right, trust) == "PARTIALLY_VERIFIED"  # as live: a bounded search over integers


async def test_run6_written_lcm_and_gcd_equation_keeps_its_check() -> None:
    text, form, (solution,) = recorded(6)
    trust = grounding.assess(text, form)
    assert trust[""].trusted, trust[""].reasons
    assert answer(solution) == [("1", "59"), ("59", "1")]
    assert await status(form, solution, trust) == "PARTIALLY_VERIFIED"  # as live
    wrong = solution.model_copy(deep=True)
    assert wrong.parts[0].machine_answer is not None
    wrong.parts[0].machine_answer.solutions = [{"x": "1", "y": "61"}]  # lcm 61 + 2·gcd 1 = 63 ≠ 61
    assert await status(form, wrong, trust) == "INCORRECT"


# --- 2. AUTHORED controls: Vieta ------------------------------------------------------------------------------------

def form(template: dict[str, Any], task: str = "compute") -> Formalization:
    return Formalization.model_validate({"parts": [{"label": "", "task": task, "template": template}]})


def value(relations: list[str], expression: str = "A") -> Formalization:
    letters = ["x1", "x2", "A"] + (["m"] if any("m" in r for r in relations) else [])
    return form({"kind": "value", "variables": letters, "expression": expression, "relations": relations})


NAMED = "Cho phương trình $x^2 - 5x + 6 = 0$ có hai nghiệm $x_1, x_2$. Tính $A = x_1^2 + x_2^2$."  # roots 2, 3; A = 13
CALLED = ("Cho phương trình $x^2 - 5x + 6 = 0$. Gọi $x_1, x_2$ là hai nghiệm của phương trình. "
          "Tính $A = x_1^2 + x_2^2$.")
DISTINCT = "Cho phương trình $x^2 - 5x + 6 = 0$ có hai nghiệm phân biệt $x_1, x_2$. Tính $A = x_1^2 + x_2^2$."
PARAMETRIC = ("Cho phương trình $x^2 - 2mx + m - 1 = 0$ có hai nghiệm $x_1, x_2$. "
              "Tính $A = x_1 + x_2 - x_1x_2$.")  # x1 + x2 = 2m, x1x2 = m − 1


@pytest.mark.parametrize("text, relations", [
    (NAMED, ["x1 + x2 = 5", "x1*x2 = 6", "A = x1^2 + x2^2"]),
    (CALLED, ["x1 + x2 = 5", "x1*x2 = 6", "A = x1^2 + x2^2"]),  # roots named in a later sentence
    (NAMED, ["2*x1 + 2*x2 = 10", "6 = x1*x2", "A = x1^2 + x2^2"]),  # scaled, sides swapped
    (NAMED, ["x1^2 - 5*x1 + 6 = 0", "x2^2 - 5*x2 + 6 = 0", "A = x1^2 + x2^2"]),  # each root satisfies the equation
    (DISTINCT, ["x1 + x2 = 5", "x1*x2 = 6", "x1 != x2", "A = x1^2 + x2^2"]),
    (PARAMETRIC, ["x1 + x2 = 2*m", "x1*x2 = m - 1", "A = x1 + x2 - x1*x2"]),
])
def test_vieta_relations_of_named_roots_are_supported(text: str, relations: list[str]) -> None:
    trust = grounding.assess(text, value(relations))[""]
    assert trust.trusted, trust.reasons


async def test_a_vieta_value_template_checks_the_answer() -> None:
    template = value(["x1 + x2 = 5", "x1*x2 = 6", "A = x1^2 + x2^2"])
    trust = grounding.assess(NAMED, template)
    right = ModelSolution.model_validate({
        "solved": True, "unsolved_reason_vi": None, "approach_vi": "x", "techniques": [],
        "parts": [{"label": "", "answer_kind": "value", "final_answer_latex": "Vậy $A = 13$.",
                   "machine_answer": {"solutions": None, "value": "13", "point": None}, "steps": ["x"]}]})
    wrong = right.model_copy(deep=True)
    assert wrong.parts[0].machine_answer is not None
    wrong.parts[0].machine_answer.value = "25"  # (x1 + x2)^2 without − 2x1x2
    assert await status(template, right, trust) in ("VERIFIED", "PARTIALLY_VERIFIED")  # confirmed, not refuted
    assert await status(template, wrong, trust) == "INCORRECT"


@pytest.mark.parametrize("text, relations, fragment", [
    (NAMED, ["x1 + x2 = -5", "x1*x2 = 6", "A = x1^2 + x2^2"], "x1 + x2 = -5"),  # wrong sign of the sum
    (NAMED, ["x1 + x2 = 5", "x1*x2 = 5", "A = x1^2 + x2^2"], "x1*x2 = 5"),  # wrong product
    (NAMED, ["x1 + x2 = 5", "x1*x2 = 6", "x1 != x2", "A = x1^2 + x2^2"], "x1 != x2"),  # distinct not stated
    # the roots are never named: "các nghiệm" gives no names x1, x2
    ("Cho phương trình $x^2 - 5x + 6 = 0$. Tính $A$ là tổng bình phương các nghiệm.",
     ["x1 + x2 = 5", "x1*x2 = 6"], "x1 + x2 = 5"),
    # two quadratic equations: whose roots x1, x2 are is not determined by this rule
    ("Cho hai phương trình $x^2 - 5x + 6 = 0$ và $x^2 - 7x + 12 = 0$ có hai nghiệm $x_1, x_2$. "
     "Tính $A = x_1^2 + x_2^2$.", ["x1 + x2 = 5", "x1*x2 = 6", "A = x1^2 + x2^2"], "x1 + x2 = 5"),
    # a pair of letters in the sentence that does not name the roots
    ("Với hai số $x_1, x_2$ bất kỳ, phương trình $x^2 - 5x + 6 = 0$ có hai nghiệm. Tính $A = x_1 + x_2$.",
     ["x1 + x2 = 5", "A = x1 + x2"], "x1 + x2 = 5"),
    # a linear equation has no Vieta relations
    ("Cho phương trình $2x - 4 = 0$ có hai nghiệm $x_1, x_2$. Tính $A = x_1 + x_2$.",
     ["x1 + x2 = 4", "A = x1 + x2"], "x1 + x2 = 4"),
])
def test_vieta_is_not_granted_beyond_its_rule(text: str, relations: list[str], fragment: str) -> None:
    trust = grounding.assess(text, value(relations))[""]
    assert not trust.trusted and any(fragment in r for r in trust.reasons), trust.reasons


# --- 3. AUTHORED controls: domain of a letter tuple ------------------------------------------------------------------

def pairs(domain: str, equation: str = "x^2 = y^2 + 140") -> Formalization:
    return form({"kind": "solutions", "variables": ["x", "y"], "equations": [equation], "domain": domain},
                task="solve")


@pytest.mark.parametrize("text, domain", [
    ("Tìm tất cả các cặp số nguyên $(x;y)$ thỏa mãn $x^2=y^2+140$.", "integer"),
    ("Tìm các cặp số nguyên $\\left(x, y\\right)$ thỏa mãn $x^2=y^2+140$.", "integer"),
    ("Tìm các cặp số nguyên dương $(x;y)$ thỏa mãn $x^2=y^2+140$.", "positive_integer"),
    ("Tìm các cặp số tự nhiên $(x;y)$ thỏa mãn $x^2=y^2+140$.", "natural"),
])
def test_a_domain_naming_a_letter_tuple_applies_to_its_letters(text: str, domain: str) -> None:
    trust = grounding.assess(text, pairs(domain))[""]
    assert trust.trusted, trust.reasons


@pytest.mark.parametrize("text, domain, fragment", [
    ("Tìm tất cả các cặp số $(x;y)$ thỏa mãn $x^2=y^2+140$.", "integer", "nguyên"),  # no domain written
    ("Tìm các cặp số nguyên $(x;y)$ thỏa mãn $x^2=y^2+140$.", "positive_integer", "nguyên dương"),  # widened
    ("Tìm các cặp số nguyên tố $(x;y)$ thỏa mãn $x^2=y^2+140$.", "integer", "nguyên"),  # primes: not read here
    # the domain words name m, not the tuple
    ("Với số nguyên $m$, tìm các cặp $(x;y)$ thỏa mãn $x + y = m$.", "integer", "nguyên"),
])
def test_a_tuple_domain_is_not_granted_beyond_its_rule(text: str, domain: str, fragment: str) -> None:
    equation = "x + y = m" if "m" in text else "x^2 = y^2 + 140"
    template = form({"kind": "solutions", "variables": ["x", "y"], "equations": [equation], "domain": domain},
                    task="solve")
    trust = grounding.assess(text, template)[""]
    assert not trust.trusted and any(fragment in r for r in trust.reasons), trust.reasons


# --- 4. AUTHORED controls: written gcd / lcm -------------------------------------------------------------------------

GCD_TEXT = "Tìm các số nguyên dương $x$ và $y$ thỏa mãn ${}$."


@pytest.mark.parametrize("written", [
    "\\operatorname{lcm}(x,y)+2\\gcd(x,y)=61",
    "\\mathrm{lcm}(x, y) + 2\\operatorname{gcd}(x, y) = 61",
    "2\\gcd\\left(x,y\\right)+\\text{lcm}(x,y)=61",
])
def test_written_gcd_and_lcm_ground_the_same_equation(written: str) -> None:
    template = pairs("positive_integer", "lcm(x,y) + 2*gcd(x,y) = 61")
    trust = grounding.assess(GCD_TEXT.replace("{}", written), template)[""]
    assert trust.trusted, trust.reasons


@pytest.mark.parametrize("written, equation", [
    ("\\operatorname{lcm}(x,y)+2\\gcd(x,y)=61", "lcm(x,y) + gcd(x,y) = 61"),  # coefficient changed
    ("\\operatorname{lcm}(x,y)+2\\gcd(x,y)=61", "gcd(x,y) + 2*lcm(x,y) = 61"),  # gcd and lcm swapped
    ("\\operatorname{lcm}(x,y)+2\\gcd(x,y)=61", "lcm(x,y) + 2*gcd(x,y) = 62"),  # constant changed
    ("\\operatorname{lcm}(x+(1),y)=6", "lcm(x+1,y) = 6"),  # an argument with parentheses: not read (bounded)
    ("\\gcd(x)=1", "gcd(x,x) = 1"),  # a one-argument gcd is not read
])
def test_gcd_and_lcm_ground_only_the_written_equation(written: str, equation: str) -> None:
    trust = grounding.assess(GCD_TEXT.replace("{}", written), pairs("positive_integer", equation))[""]
    assert not trust.trusted and any("phương trình" in r for r in trust.reasons), trust.reasons
