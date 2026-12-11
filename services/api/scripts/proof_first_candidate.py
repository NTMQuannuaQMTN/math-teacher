"""OFFLINE candidate only. Not imported by the API, worker, examiner or acceptance policy.

Schema order is guidance to an autoregressive model, not proof it will comply or improve.
All normal solution validation is inherited; replies remain untrusted mathematical drafts.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from pydantic import GetJsonSchemaHandler
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from app.solvers.schemas import ModelSolution, PartSolution

PART_ORDER = ("label", "answer_kind", "steps", "final_answer_latex", "machine_answer")
INSTRUCTION = """
Experimental output order: within EACH part emit label, answer_kind, steps, final_answer_latex,
machine_answer, in that order. Write the complete justified proof steps first. Then derive the final answer
and machine answer from those completed steps and check they agree. Never guess the answer before the proof.
Keep every existing mathematical, curriculum, completeness and JSON requirement. A proof with gaps is still
unacceptable. This ordering instruction does not permit omitting hard parts or changing the problem.
"""


class ProofFirstPart(PartSolution):
    @classmethod
    def __get_pydantic_json_schema__(cls, core: CoreSchema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        schema = handler(core)
        properties = schema["properties"]
        if set(properties) != set(PART_ORDER):
            raise ValueError("Production part fields changed; review the offline candidate before use")
        schema["properties"] = {key: properties[key] for key in PART_ORDER}
        schema["required"] = list(PART_ORDER)
        return schema


class ProofFirstSolution(ModelSolution):
    parts: list[ProofFirstPart] = deepcopy(ModelSolution.model_fields["parts"])


def candidate_system(production_system: str) -> str:
    return production_system + "\n" + INSTRUCTION


def proof_first_json(value: ModelSolution) -> dict[str, Any]:
    """Reserialize a SAVED draft without repairing, solving or editing its mathematics."""
    data = value.model_dump(mode="json")
    data["parts"] = [{key: part[key] for key in PART_ORDER} for part in data["parts"]]
    return data


def as_production(candidate: ProofFirstSolution) -> ModelSolution:
    """Restore the production type before any normal verification; no finding or answer is changed."""
    return ModelSolution.model_validate(candidate.model_dump())
