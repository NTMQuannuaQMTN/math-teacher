"""Verified or best effort (verification.trust): "verified" needs every condition; anything missing is named.
No database."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from app.models import Question
from app.verification import acceptance, trust


def stored(status: str = "VERIFIED", *, examiner: str = "reviewed", reason: str = "accepted",
           kind: str = "solutions") -> acceptance.Presented:
    solved = reason != "not_solved"
    result: dict[str, Any] = {
        "solution": {"solved": solved, "unsolved_reason_vi": None if solved else "…", "approach_vi": "…",
                     "techniques": [], "parts": [{"label": "", "answer_kind": kind, "final_answer_latex": "$x=2$",
                                                  "steps": ["…"], "machine_answer": {}}] if solved else []},
        "verdicts": [], "evidence": [], "curriculum_findings": [], "hints": [],
        "acceptance": {"version": 1, "reason": reason, "examiner": examiner,
                       "unresolved": "both" if reason in ("answer_refuted", "blocking_findings") else None,
                       "message_vi": "…" if reason != "accepted" else None},
    }
    return acceptance.presented(result, status, "COMPLIANT")


def test_verified_needs_an_exact_answer_check_a_reviewed_text_and_an_undoubted_problem() -> None:
    assert trust.assess(stored(), ocr_doubt=False, stale=False) == trust.Trust("verified")


@pytest.mark.parametrize(("view", "ocr_doubt", "stale", "reasons"), [
    (stored("PARTIALLY_VERIFIED"), False, False, ("answer_partially_checked",)),
    (stored("PARTIALLY_VERIFIED", kind="proof"), False, False, ("answer_partially_checked",)),  # proofs never VERIFIED
    (stored("UNVERIFIED"), False, False, ("answer_not_checked",)),
    (stored(examiner="unavailable"), False, False, ("steps_not_reviewed",)),
    (stored(examiner="earlier_version"), False, False, ("steps_not_reviewed",)),
    (stored(examiner="unknown"), False, False, ("steps_not_reviewed",)),  # rows stored before the policy
    (stored(), True, False, ("ocr_uncertain",)),
    (stored(), False, True, ("question_changed",)),
    (stored("UNVERIFIED", examiner="unavailable"), True, True,
     ("answer_not_checked", "steps_not_reviewed", "ocr_uncertain", "question_changed")),
])
def test_anything_missing_makes_it_best_effort_and_says_why(view: acceptance.Presented, ocr_doubt: bool, stale: bool,
                                                            reasons: tuple[str, ...]) -> None:
    assert trust.assess(view, ocr_doubt=ocr_doubt, stale=stale) == trust.Trust("best_effort", reasons)  # type: ignore[arg-type]


@pytest.mark.parametrize("reason", ["not_solved", "answer_refuted", "blocking_findings", "unreviewed_quarantine"])
def test_no_lesson_gets_no_label(reason: str) -> None:
    view = stored("INCORRECT" if reason == "answer_refuted" else "VERIFIED", reason=reason)
    assert trust.assess(view, ocr_doubt=False, stale=False) == trust.Trust("none")


def test_a_row_without_a_result_gets_no_label() -> None:
    assert trust.assess(acceptance.presented(None, None, None), ocr_doubt=False, stale=False).level == "none"


def question(**overrides: Any) -> Question:
    values: dict[str, Any] = {"origin": "ocr", "latex": "Giải $x^2=4$.", "ocr_latex": "Giải $x^2=4$.",
                              "subquestions": [], "ocr_subquestions": [], "flags": [],
                              "ocr_confidence": Decimal("0.95")}
    return Question(**{**values, **overrides})


DOUBT = {"code": trust.OCR_DOUBT_FLAG, "severity": "info", "message": "Đề được xác nhận … AI chưa chắc chắn: …"}


def test_ocr_doubt_is_kept_only_while_the_text_is_what_ocr_read() -> None:
    assert trust.ocr_doubts(question()) == []
    assert trust.ocr_doubts(question(flags=[DOUBT])) == [DOUBT["message"]]
    assert trust.ocr_doubts(question(flags=[DOUBT], latex="Giải $x^2=9$.")) == []  # the student edited the text
    assert trust.ocr_doubts(question(flags=[DOUBT], subquestions=[{"label": "a)", "latex": "…"}])) == []
    assert trust.ocr_doubts(question(origin="manual", flags=[DOUBT])) == []  # typed by the student


def test_rows_confirmed_before_the_marker_fall_back_on_the_stored_ocr_confidence() -> None:
    assert trust.ocr_doubts(question(ocr_confidence=Decimal("0.60"))) == ["Độ tin cậy nhận dạng thấp."]
    assert trust.ocr_doubts(question(ocr_confidence=Decimal("0.60"), latex="Giải $x^2=9$.")) == []
    assert trust.ocr_doubts(question(ocr_confidence=None)) == []


def test_reason_codes_match_the_api_schema() -> None:
    from typing import get_args

    from app.api.v1.schemas import SolutionOut

    annotation = SolutionOut.model_fields["trust_reasons"].annotation
    assert set(get_args(get_args(annotation)[0])) == set(trust.REASONS)
    assert set(get_args(SolutionOut.model_fields["trust"].annotation)) == {"verified", "best_effort", "none"}
