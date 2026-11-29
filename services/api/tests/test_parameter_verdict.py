"""Verdicts for the 'parameter' template: a proof 'khi và chỉ khi m = …' and a 'tìm m' answer."""

from __future__ import annotations

from typing import Any

from app.solvers.schemas import Formalization, ModelSolution
from app.tools.sandbox import run_check
from app.verification.verdict import verify_solution

_TEMPLATE = {"kind": "parameter", "variables": ["m"], "equation": "x^2-2*(m-1)*x+m-3=0", "unknown": "x",
             "roots": ["x1", "x2"], "property": ["x1^2+x2^2=10"]}


def _solution(solutions: list[dict[str, str]] | None) -> ModelSolution:
    return ModelSolution.model_validate({
        "solved": True, "unsolved_reason_vi": None, "approach_vi": "Vi-ét.", "techniques": [],
        "parts": [{"label": "", "answer_kind": "solution_set" if solutions is not None else "proof",
                   "final_answer_latex": "…", "steps": ["…"],
                   "machine_answer": {"solutions": solutions, "value": None, "point": None}}]})


async def _status(task: str, template: dict[str, Any], solutions: list[dict[str, str]] | None) -> str:
    formalization = Formalization.model_validate({"parts": [{"label": "", "task": task, "template": template}]})
    _, _, status = await verify_solution(formalization, _solution(solutions), run_check)
    return status


async def test_find_m_answer_is_checked_in_both_directions() -> None:
    assert await _status("compute", _TEMPLATE, [{"m": "0"}, {"m": "5/2"}]) == "PARTIALLY_VERIFIED"
    assert await _status("compute", _TEMPLATE, [{"m": "0"}]) == "INCORRECT"  # lost m = 5/2
    assert await _status("compute", _TEMPLATE, [{"m": "0"}, {"m": "5/2"}, {"m": "1"}]) == "INCORRECT"
    assert await _status("compute", _TEMPLATE, None) == "UNVERIFIED"


async def test_iff_proof_checks_the_stated_values() -> None:
    assert await _status("prove", {**_TEMPLATE, "values": ["0", "5/2"]}, None) == "PARTIALLY_VERIFIED"
    # a statement the checker refutes points at the formalization, never at the proof
    assert await _status("prove", {**_TEMPLATE, "values": ["0"]}, None) == "UNVERIFIED"


def test_the_kind_written_as_the_task_is_read_as_solve() -> None:
    part = Formalization.model_validate({"parts": [{"label": "", "task": "parameter", "template": _TEMPLATE}]}).parts[0]
    assert part.task == "solve"
