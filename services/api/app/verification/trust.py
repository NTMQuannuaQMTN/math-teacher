"""Verified or best effort: the one label a student reads before trusting a solution.

The tool labels (VERIFIED / PARTIALLY_VERIFIED / UNVERIFIED, verification.verdict) and the acceptance decision
(verification.acceptance) are precise but take five words to explain. Students get one plain answer instead:

- `verified` ("Đã kiểm chứng"): every one of these holds —
  1. the attempt was accepted (no refuted answer, no unresolved blocking finding);
  2. the tool label is VERIFIED: every answer was checked exactly or exhaustively by an independent tool check
     (proof parts can never reach VERIFIED: a checked statement does not make a written proof valid);
  3. the examiner (a second, independent read) reviewed this exact version and raised nothing blocking;
  4. the problem text the solution is about is not in doubt: the question was not confirmed unchanged over OCR
     uncertainty (`ocr_doubts`), and it was not edited after the solve.
- `best_effort` ("Tham khảo"): a lesson students may read, but at least one of the above is missing. `reasons` lists
  which, so the page can say why in Vietnamese. Nothing here is ever presented as certain.
- `none`: there is no lesson to label (not finished, the solver declined, or the attempt was withheld).

The examiner is a language model, not a proof checker: "verified" means "the answer was checked exactly and a second
read found no error", never "proved correct". apps/web/lib/api.ts (TRUST_LABELS) carries the student-facing words.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from ..models import Question
    from .acceptance import Presented

Level = Literal["verified", "best_effort", "none"]
Reason = Literal["answer_partially_checked", "answer_not_checked", "steps_not_reviewed", "ocr_uncertain",
                 "question_changed"]
REASONS: tuple[Reason, ...] = ("answer_partially_checked", "answer_not_checked", "steps_not_reviewed",
                               "ocr_uncertain", "question_changed")

# OCR doubts the student settles by reviewing (documents.service.REVIEW_FLAGS). Confirming a question drops these
# flags from the review list; when the text was confirmed UNCHANGED, the doubt is kept under this persistent code so
# a solution of that text is never labelled verified (documents.service.update_question).
OCR_DOUBT_FLAG = "ocr_doubt_confirmed"
# segmentation.LOW_CONFIDENCE: below it, OCR flags the question for review.
OCR_LOW_CONFIDENCE = 0.85


@dataclass(frozen=True)
class Trust:
    level: Level
    reasons: tuple[Reason, ...] = field(default_factory=tuple)


def ocr_doubts(question: Question) -> list[str]:
    """Why the confirmed problem text may still differ from the paper (empty: no known doubt).

    A doubt counts only while the text is exactly what OCR read: a student who edited the text has reviewed it.
    Rows confirmed before OCR_DOUBT_FLAG existed lost their review flags; for them the stored OCR confidence decides.
    """
    if question.origin != "ocr":
        return []
    unchanged = question.latex == question.ocr_latex and list(question.subquestions or []) == \
        list(question.ocr_subquestions or [])
    if not unchanged:
        return []
    doubts = [str(f.get("message") or "") for f in question.flags or [] if f.get("code") == OCR_DOUBT_FLAG]
    if not doubts and question.ocr_confidence is not None and float(question.ocr_confidence) < OCR_LOW_CONFIDENCE:
        doubts.append("Độ tin cậy nhận dạng thấp.")
    return doubts


def assess(view: Presented, *, ocr_doubt: bool, stale: bool) -> Trust:
    """The label for a stored solution as students may see it (`solvers.service.presented`)."""
    decision = view.acceptance
    if decision is None or not decision.accepted:
        return Trust("none")
    reasons: list[Reason] = []
    status = view.verification_status
    if status == "PARTIALLY_VERIFIED":
        reasons.append("answer_partially_checked")
    elif status != "VERIFIED":
        reasons.append("answer_not_checked")
    if decision.examiner != "reviewed":
        reasons.append("steps_not_reviewed")
    if ocr_doubt:
        reasons.append("ocr_uncertain")
    if stale:
        reasons.append("question_changed")
    return Trust("best_effort", tuple(reasons)) if reasons else Trust("verified")
