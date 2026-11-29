"""Lossless recovery of over-long step lists (app/solvers/schemas.py, PartSolution._fit_long_step_lists).

Seen live 2026-11-28 (hanoi-2025-chuyen/III.1b): 4 of 4 plain solver replies were valid except for having 50-59
steps, so the 40-step limit discarded every one of them and the solve failed after 25 minutes. The fixture is one of
those replies, exactly as returned.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.agents.orchestrator import SolveInput
from app.container import Container
from app.diagnostics import evidence
from app.providers.gateway import extract_json, require_all_fields
from app.solvers.schemas import MAX_STEPS, Formalization, ModelSolution, merge_steps
from app.verification.verdict import verify_solution
from tests.conftest import ScriptedProvider
from tests.test_solving import FORMAL_REPLY, local_run, orchestrator, part, solution

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "solver_reply_59_steps.json").read_text(encoding="utf-8"))


def long_solution(n: int) -> dict[str, Any]:
    body = solution(part(solutions=[{"x": "2"}, {"x": "3"}])).model_dump()
    body["parts"][0]["steps"] = [f"Bước {i}: $x_{{{i}}}$." for i in range(1, n + 1)]
    return body


@pytest.mark.parametrize("n", [41, 59, 80, 81, 200])
def test_merging_keeps_every_step_in_order(n: int) -> None:
    steps = [f"step {i}" for i in range(n)]
    merged = merge_steps(steps, MAX_STEPS)
    assert len(merged) == MAX_STEPS
    assert "\n".join(merged).split("\n") == steps  # nothing lost, nothing reordered
    sizes = [len(group.split("\n")) for group in merged]
    assert max(sizes) - min(sizes) <= 1


def test_at_most_40_steps_are_left_untouched_and_bad_input_still_fails() -> None:
    forty = ModelSolution.model_validate(long_solution(40))
    assert forty.parts[0].steps == long_solution(40)["parts"][0]["steps"]
    with pytest.raises(ValidationError):  # not a list of strings: no recovery, the schema error stands
        ModelSolution.model_validate({**long_solution(3), "parts": [{**long_solution(3)["parts"][0],
                                                                       "steps": [{"x": 1}] * 50}]})
    with pytest.raises(ValidationError):
        ModelSolution.model_validate({**long_solution(3), "parts": [{**long_solution(3)["parts"][0], "steps": []}]})


def test_the_schema_shown_to_the_model_is_unchanged() -> None:
    schema = require_all_fields(ModelSolution.model_json_schema())
    assert schema["$defs"]["PartSolution"]["properties"]["steps"]["maxItems"] == 40


async def test_the_live_reply_is_recovered_and_still_judged_by_the_tools() -> None:
    """The real 59-step reply now parses with all its text, and the tools still refuse its answer: P = 4 at
    (2, 2, 2), a point that violates the hypothesis (the reference minimum is 8)."""
    assert FIXTURE["parse_errors_before"][0]["type"] == "too_long"
    raw = extract_json(FIXTURE["reply"])
    recovered = ModelSolution.model_validate(raw)
    steps = recovered.parts[0].steps
    assert len(raw["parts"][0]["steps"]) == 59 and len(steps) == MAX_STEPS
    assert "\n".join(steps).split("\n") == [s.strip() for s in raw["parts"][0]["steps"]]
    _, _, status = await verify_solution(Formalization.model_validate(FIXTURE["formalization"]), recovered, local_run)
    assert status == "INCORRECT"


async def test_the_solver_keeps_a_long_reply_instead_of_repairing_it(container: Container, provider: ScriptedProvider,
                                                                     tmp_path: Path) -> None:
    provider.push(FORMAL_REPLY)
    provider.push(json.dumps(long_solution(45), ensure_ascii=False))
    path = tmp_path / "e.jsonl"
    with evidence.recording(evidence.Recorder(path, "steps")):
        outcome = await orchestrator(container).run_solve(SolveInput("Giải $x^2-5x+6=0$.", ["algebra"], None))
    assert outcome.best is not None and outcome.best.status == "VERIFIED"
    assert len(outcome.best.solution.parts[0].steps) == MAX_STEPS
    assert len([r for r in provider.requests if r.schema_name == "solution"]) == 1  # no JSON repair round needed
    merged = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
              if '"steps_merged"' in line]
    assert merged and {(r["steps_returned"], r["steps_kept"]) for r in merged} == {(45, 40)}
