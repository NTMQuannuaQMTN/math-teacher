from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.agents.orchestrator import Attempt
from app.solvers.schemas import Formalization, ModelSolution
from app.tools.sandbox import run_check
from app.verification import grounding
from app.verification.verdict import verify_solution

PROBLEM = ("Cho $a,b,c$ là các số thực thỏa mãn $a+b+c=0$ và "
           "$a^2+c^2-4bc-2b+2=0$. Tính $M=abc$.")
RELATIONS = ["a+b+c=0", "a^2+c^2-4*b*c-2*b+2=0"]


def value_form(relations: list[str], expression: str = "M") -> Formalization:
    return Formalization.model_validate({"parts": [{"label": "", "task": "compute", "template": {
        "kind": "value", "variables": ["a", "b", "c", "M"] + (["N"] if any("N" in r for r in relations) else []),
        "expression": expression, "relations": relations,
    }}]})


def answer(value: str) -> ModelSolution:
    return ModelSolution.model_validate({
        "solved": True, "unsolved_reason_vi": None, "approach_vi": "Hoàn thành bình phương.", "techniques": [],
        "parts": [{"label": "", "answer_kind": "value", "final_answer_latex": f"$M={value}$.",
                   "machine_answer": {"value": value, "solutions": None, "point": None}, "steps": [
                       "Ta có $2(a+3b/2)^2+(b-2)^2/2=0$, suy ra $b=2,a=-3,c=1$." ]}],
    })


def test_written_target_name_requires_its_definition_in_the_template() -> None:
    trust = grounding.assess(PROBLEM, value_form(RELATIONS))[""]
    assert not trust.trusted and any("định nghĩa" in r for r in trust.reasons)


@pytest.mark.parametrize("definition", ["M=a*b*c", "a*b*c=M", "2*M=2*a*b*c"])
def test_faithful_named_target_keeps_exact_or_scaled_definition(definition: str) -> None:
    trust = grounding.assess(PROBLEM, value_form([*RELATIONS, definition]))[""]
    assert trust.trusted, trust.reasons


def test_direct_expression_does_not_need_an_unused_target_name_relation() -> None:
    trust = grounding.assess(PROBLEM, value_form(RELATIONS, "a*b*c"))[""]
    assert trust.trusted, trust.reasons


@pytest.mark.parametrize("include_inner", [False, True])
def test_target_aliases_require_every_referenced_definition(include_inner: bool) -> None:
    text = PROBLEM.replace("Tính $M=abc$.", "Đặt $N=abc$. Tính $M=N$.")
    relations = [*RELATIONS, "M=N"] + (["N=a*b*c"] if include_inner else [])
    trust = grounding.assess(text, value_form(relations))[""]
    assert trust.trusted is include_inner, trust.reasons


@pytest.mark.parametrize("defined", [False, True])
def test_extremum_target_name_cannot_be_left_free(defined: bool) -> None:
    form = Formalization.model_validate({"parts": [{"label": "", "task": "extremum", "template": {
        "kind": "extremum", "variables": ["x", "P"], "objective": "P", "sense": "min",
        "conditions": ["P=x^2"] if defined else [], "positive": False, "domain": "real",
    }}]})
    trust = grounding.assess("Cho $x$ là số thực. Tìm giá trị nhỏ nhất của $P=x^2$.", form)[""]
    assert trust.trusted is defined, trust.reasons


async def test_quarantine_stops_false_counterexample_but_does_not_auto_accept() -> None:
    form = value_form(RELATIONS)
    trust = grounding.assess(PROBLEM, form)

    async def forbidden_check(*args, **kwargs):
        pytest.fail("An unlinked target must not reach a numeric checker")

    lesson = answer("-6")
    verdicts, evidence, status = await verify_solution(form, lesson, forbidden_check, trust)
    assert status == "UNVERIFIED" and not any(e.outcome == "refuted" for e in evidence)
    attempt = Attempt(lesson, verdicts, evidence, status, None, None)
    assert attempt.acceptance().reason == "unreviewed_quarantine"


async def test_a_faithful_template_still_refutes_a_real_wrong_answer() -> None:
    form = value_form([*RELATIONS, "M=a*b*c"])
    trust = grounding.assess(PROBLEM, form)
    correct = await verify_solution(form, answer("-6"), run_check, trust)
    wrong = await verify_solution(form, answer("-5"), run_check, trust)
    assert correct[2] != "INCORRECT" and not any(e.outcome == "refuted" for e in correct[1])
    assert wrong[2] == "INCORRECT" and any(e.outcome == "refuted" for e in wrong[1])


async def test_finite_named_target_still_confirms_and_refutes_exactly() -> None:
    form = Formalization.model_validate({"parts": [{"label": "", "task": "compute", "template": {
        "kind": "value", "variables": ["x", "M"], "expression": "M",
        "relations": ["x^2=4", "M=x^2"],
    }}]})
    trust = grounding.assess("Cho số thực $x$ thỏa mãn $x^2=4$. Tính $M=x^2$.", form)
    assert trust[""].trusted, trust[""].reasons
    correct = await verify_solution(form, answer("4"), run_check, trust)
    wrong = await verify_solution(form, answer("5"), run_check, trust)
    assert correct[2] == "VERIFIED"
    assert wrong[2] == "INCORRECT" and any(e.strength == "exact" for e in wrong[1])


async def test_saved_hanoi_correct_proof_is_not_refuted_by_the_unlinked_target() -> None:
    saved = json.loads((Path(__file__).parent / "fixtures/named_target_definition/hanoi-20261211.json").read_text())
    form = Formalization.model_validate(saved["formalization"])
    lesson = ModelSolution.model_validate(saved["solution"])
    trust = grounding.assess(saved["problem_text"], form)
    assert trust["1"].trusted and not trust["2"].trusted

    async def forbidden_check(*args, **kwargs):
        pytest.fail("The saved incomplete template must not produce another false counterexample")

    verdicts, evidence, status = await verify_solution(form, lesson, forbidden_check, trust)
    assert status == "UNVERIFIED" and not any(e.outcome == "refuted" for e in evidence)
    assert Attempt(lesson, verdicts, evidence, status, None, None).acceptance().reason == "unreviewed_quarantine"
