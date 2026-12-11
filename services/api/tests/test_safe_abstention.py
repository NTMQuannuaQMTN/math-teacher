from __future__ import annotations

import copy
import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.api.v1.serialize import solution_out
from app.models import Solution
from app.verification.acceptance import of_stored


def stored_result(*, solved: bool) -> dict:
    return {
        "solution": {
            "solved": solved,
            "unsolved_reason_vi": None if solved else "Đề bài thiếu điều kiện vì T không phải là hằng số.",
            "approach_vi": "Lập luận chưa được kiểm tra.",
            "techniques": ["algebraic_identities"],
            "parts": [{"label": "b)", "answer_kind": "value", "steps": ["Ta có $1+1=2$."],
                       "final_answer_latex": "$2$", "machine_answer": {"value": "2"}}],
        },
        "verdicts": [], "evidence": [], "curriculum_findings": [], "hints": [],
    }


def row_for(result: dict) -> Solution:
    now = datetime.now(UTC)
    return Solution(id=uuid.uuid4(), question_id=uuid.uuid4(), owner_id=uuid.uuid4(), question_version=1,
                    status="done", verification_status="UNSOLVED", curriculum_status="NOT_CHECKED",
                    topics=["algebra"], result=result, attempts=1, cost_sgd=Decimal(0), from_cache=False,
                    policy_version="p", pipeline_version="v", created_at=now, updated_at=now)


@pytest.mark.parametrize("revealed", [False, True])
@pytest.mark.parametrize("has_decision_record", [False, True])
def test_declined_solution_does_not_publish_unverified_math_or_raw_reason(
    revealed: bool, has_decision_record: bool,
) -> None:
    raw = stored_result(solved=False)
    decision = of_stored(raw, "UNSOLVED", "NOT_CHECKED")
    assert decision is not None and decision.reason == "not_solved"
    if has_decision_record:
        raw["acceptance"] = decision.record()
    original = copy.deepcopy(raw)
    view = solution_out(row_for(raw), 1, revealed=revealed, hints_revealed=10)
    assert view.acceptance == "not_solved" and view.solved is False
    assert view.unsolved_reason_vi == (
        "Hệ thống chưa tìm được lời giải đủ tin cậy cho bài này. Em có thể bấm “Giải lại”."
    )
    assert view.parts == [] and view.approach_vi is None and view.techniques == []
    assert view.evidence == [] and view.curriculum_findings == []
    assert view.hints == [] and view.hints_total == 0
    assert raw == original  # Raw mathematical content remains available for investigation.
    assert of_stored(raw, "UNSOLVED", "NOT_CHECKED") == decision


def test_accepted_lesson_still_shows_its_original_content() -> None:
    raw = stored_result(solved=True)
    row = row_for(raw)
    row.verification_status = "VERIFIED"
    view = solution_out(row, 1, revealed=True)
    assert view.acceptance == "accepted" and view.solved is True
    assert view.approach_vi == raw["solution"]["approach_vi"]
    assert view.parts[0].steps == raw["solution"]["parts"][0]["steps"]
    assert view.parts[0].final_answer_latex == "$2$"
