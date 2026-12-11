from __future__ import annotations

import copy
import json
from typing import Any

import pytest
from pydantic import ValidationError

from app.container import Container
from app.providers.base import ChatMessage
from app.providers.gateway import extract_json, require_all_fields
from app.solvers.schemas import ModelSolution
from scripts.proof_first_candidate import (
    PART_ORDER,
    ProofFirstSolution,
    as_production,
    candidate_system,
    proof_first_json,
)
from tests.conftest import ScriptedProvider
from tests.test_gateway import CTX


def sample() -> dict[str, Any]:
    return {"solved": True, "unsolved_reason_vi": None, "approach_vi": "Tính tổng.", "techniques": [],
            "parts": [{"label": "", "answer_kind": "value", "steps": ["Ta có $1+1=2$."],
                       "final_answer_latex": "$2$",
                       "machine_answer": {"solutions": None, "value": "2", "point": None}}]}


def canonical_schema(value: Any) -> Any:
    if isinstance(value, dict):
        return {key.replace("ProofFirstPart", "PartSolution"): canonical_schema(item)
                for key, item in value.items() if key != "title"}
    if isinstance(value, list):
        return sorted(value) if all(isinstance(item, str) for item in value) else [canonical_schema(v) for v in value]
    if isinstance(value, str):
        return value.replace("ProofFirstPart", "PartSolution")
    return value


def test_candidate_changes_only_schema_order_and_keeps_production_schema_pristine() -> None:
    production = copy.deepcopy(ModelSolution.model_json_schema())
    candidate = ProofFirstSolution.model_json_schema()
    part = candidate["$defs"]["ProofFirstPart"]
    assert tuple(part["properties"]) == PART_ORDER and tuple(part["required"]) == PART_ORDER
    assert canonical_schema(candidate) == canonical_schema(production)
    assert ModelSolution.model_json_schema() == production


@pytest.mark.parametrize("proof_first", [False, True])
def test_both_reply_orders_parse_to_the_same_production_solution(proof_first: bool) -> None:
    original = ModelSolution.model_validate(sample())
    data = proof_first_json(original) if proof_first else original.model_dump()
    converted = as_production(ProofFirstSolution.model_validate_json(json.dumps(data)))
    assert converted == original and converted.model_dump_json() == original.model_dump_json()


def test_inherited_lossless_step_normalization_is_preserved() -> None:
    data = sample()
    data["parts"][0]["steps"] = [f"Bước {index}." for index in range(59)]
    original = ModelSolution.model_validate(data)
    assert as_production(ProofFirstSolution.model_validate(data)) == original
    assert len(original.parts[0].steps) == 40
    assert all(f"Bước {index}." in "\n".join(original.parts[0].steps) for index in range(59))


@pytest.mark.parametrize("defect", ["empty_steps", "long_answer", "too_many_parts", "missing_machine_answer"])
def test_invalid_replies_are_rejected_by_both_schemas(defect: str) -> None:
    data = sample()
    if defect == "empty_steps":
        data["parts"][0]["steps"] = []
    elif defect == "long_answer":
        data["parts"][0]["final_answer_latex"] = "x" * 2001
    elif defect == "too_many_parts":
        data["parts"] *= 13
    else:
        del data["parts"][0]["machine_answer"]
    for schema in (ModelSolution, ProofFirstSolution):
        with pytest.raises(ValidationError):
            schema.model_validate(data)


def test_reordering_does_not_repair_a_wrong_final_answer_or_fill_in_a_truncated_reply() -> None:
    data = sample()
    data["parts"][0]["final_answer_latex"] = "$3$"  # steps still say 2
    original = ModelSolution.model_validate(data)
    assert as_production(ProofFirstSolution.model_validate(proof_first_json(original))) == original
    assert original.parts[0].final_answer_latex == "$3$"
    with pytest.raises(json.JSONDecodeError):
        extract_json('{"parts":[{"steps":["correct calculation"]')


async def test_real_gateway_sends_candidate_schema_to_a_scripted_provider_only(
    container: Container, provider: ScriptedProvider,
) -> None:
    original_system = "Preserve all mathematical and curriculum requirements."
    system = candidate_system(original_system)
    assert system.startswith(original_system) and "steps, final_answer_latex" in system
    provider.push(json.dumps(proof_first_json(ModelSolution.model_validate(sample()))))
    reply = await container.gateway.structured(
        tier="reasoning", ctx=CTX, output=ProofFirstSolution, max_tokens=1000,
        schema_name="offline_proof_first", temperature=0.2, thinking=False, timeout_seconds=40,
        messages=[ChatMessage(role="system", content=system), ChatMessage(role="user", content="Tính 1+1.")])
    request = provider.requests[0]
    assert request.max_tokens == 1000 and request.temperature == 0.2 and request.timeout_seconds == 40
    assert request.thinking is False and request.reasoning_effort is None
    schema = request.response_schema
    assert schema == require_all_fields(ProofFirstSolution.model_json_schema())
    assert tuple(schema["$defs"]["ProofFirstPart"]["properties"]) == PART_ORDER
    # This route has no native structured output: verify the schema is also in the actual prompt.
    text = "\n".join(str(message.content) for message in request.messages)
    start = text.index('"ProofFirstPart"')
    props = text.index('"properties"', start)
    assert text.index('"steps"', props) < text.index('"final_answer_latex"', props)
    assert as_production(reply.value) == ModelSolution.model_validate(sample())
