"""Acceptance policy: may a solve attempt be presented to students as a lesson?

One rule set for every path that turns an attempt into something a student may trust: choosing the best attempt,
the copy edit, what the solve job stores, the shared cache, hints, tutoring and the API view, including rows stored
before this policy existed (read through `presented`, never rewritten).

Seen in the 2026-11-28 four-topic evaluation: hcm-2025-chuyen/3a returned a proof with examiner errors at steps 2 and
3 as PARTIALLY_VERIFIED (the label only meant "the statement held on 24 sampled figures"), with hints, and eligible
for the cross-user cache.

Rules, in order:
1. `not_solved`: the solver itself declined (solved = false). Not a lesson; the solver's own reason is shown.
2. `answer_refuted`: a tool check refuted the answer (INCORRECT). Withheld.
3. `blocking_findings`: an unresolved blocking mathematical finding: an examiner "error" or "gap", or a deterministic
   defect (the same step written again and again, a wrong cell in a residue table). Withheld. Findings are tied to
   the version they were made on. The copy editor only deletes and trims text, so it cannot repair mathematics: a
   finding on text the edit kept stays, even if the examiner's re-read of the edited version does not repeat it.
   A finding on a step the edit deleted is about text no longer shown; the re-read of the exact edited version
   decides, and the finding stays in the record (`on_deleted_steps`). Only a new solver attempt resolves findings.
   Examiner "presentation" notes and curriculum warnings never block.
4. `unreviewed_quarantine`: a part's verification template was quarantined (verification.grounding: not supported by
   the question) and the examiner did not read this exact version. Removing an invalid check is not evidence that the
   answer is right, so an unavailable examiner is no route to acceptance. Withheld.
5. `accepted`: everything else, with its tool label unchanged. Accepted is not "proved": VERIFIED is an exact answer
   check, PARTIALLY_VERIFIED a bounded search, sampled figures or an attained value, UNVERIFIED no tool check at all,
   and the examiner finding nothing is no proof either (`examiner` says whether it read this exact version).

Limits: the policy can only act on what the tools and the examiner reported. A wrong answer that no check refutes and
the examiner does not flag is accepted. haiphong-2025-chuyen/5b (answer 8, reference 10) is withheld only because
the examiner reported a gap in the upper-bound argument at step 17; the same examiner called the answer 8 correct,
and no tool checks it. A multi-part solution is accepted or withheld as a whole.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from .verdict import DISPLAY_MISMATCH_VI

if TYPE_CHECKING:
    from ..agents.critic import CriticIssue, Critique
    from ..solvers.schemas import EvidenceOut, ModelSolution, PartVerdict

Reason = Literal["accepted", "not_solved", "answer_refuted", "blocking_findings", "unreviewed_quarantine"]
# What remains unresolved in a withheld attempt: the written reasoning only ("proof": for an answer question, the
# answer itself was checked exactly), or the answer as well ("both").
Unresolved = Literal["proof", "both"]
Examiner = Literal["reviewed", "earlier_version", "unavailable", "unknown"]

BLOCKING_SEVERITIES = ("error", "gap")
# The note `mark_remaining_issues` appends to a verdict for unresolved blocking findings. Rows stored before this
# policy carry no acceptance record; this note (and the defect texts) is how their findings are recognised.
REMAINING_ISSUES_NOTE = " Kiểm tra chéo còn phát hiện: "
# Openings of the deterministic defects (orchestrator.repeated_steps, verification.tables.table_defects,
# verification.modular_claims.defects).
DEFECT_MARKERS = ("Lời giải lặp lại nguyên văn các bước đã viết", "có ô tính sai",
                  "Kiểm tra đủ theo modulo cho thấy khẳng định sai")

_MESSAGES: dict[tuple[Reason, str], str] = {
    ("answer_refuted", "answer"): "Đáp số tìm được đã bị công cụ kiểm tra bác bỏ, nên hệ thống chưa đưa ra lời giải "
                                  "cho bài này. Em có thể bấm “Giải lại”.",
    ("blocking_findings", "proof"): "Chứng minh tìm được còn lỗi hoặc thiếu lập luận chưa được khắc phục, nên hệ "
                                    "thống chưa đưa ra lời giải cho bài này. Em có thể bấm “Giải lại”.",
    ("blocking_findings", "checked_answer"): "Đáp số đã được công cụ kiểm tra, nhưng lời giải còn lỗi hoặc thiếu lập "
                                             "luận chưa được khắc phục, nên hệ thống chưa đưa ra lời giải cho bài "
                                             "này. Em có thể bấm “Giải lại”.",
    ("blocking_findings", "both"): "Cả đáp số và lời giải đều chưa được xác nhận: lời giải còn lỗi hoặc thiếu lập luận "
                                   "chưa được khắc phục. Hệ thống chưa đưa ra lời giải cho bài này. Em có thể bấm "
                                   "“Giải lại”.",
    ("unreviewed_quarantine", "both"): "Bài này chưa có phép kiểm tra tự động đáng tin cậy và lời giải chưa được giám "
                                       "khảo đọc, nên hệ thống chưa đưa ra lời giải cho bài này. Em có thể bấm "
                                       "“Giải lại”.",
}


@dataclass(frozen=True)
class Acceptance:
    reason: Reason
    unresolved: Unresolved | None = None
    examiner: Examiner = "unknown"
    findings: tuple[str, ...] = ()  # the blocking findings, as Vietnamese text
    message_vi: str | None = None  # student-facing explanation of a withheld attempt
    reviewed_digest: str | None = None  # the solution version the examiner read
    solution_digest: str | None = None  # the version this decision is about
    attempt_status: str | None = None  # the tool label of the attempt, before it was withheld
    attempt_curriculum_status: str | None = None
    carried_findings: int = 0  # findings made on the pre-edit version about text the edit kept
    on_deleted_steps: tuple[str, ...] = ()  # findings on steps the edit deleted (the re-read decided)

    @property
    def accepted(self) -> bool:
        return self.reason == "accepted"

    @property
    def withheld(self) -> bool:
        """A solved attempt kept from students: a known mathematical problem, or an unchecked one (quarantine)."""
        return self.reason in ("answer_refuted", "blocking_findings", "unreviewed_quarantine")

    def record(self) -> dict[str, Any]:
        return {"version": 1, "reason": self.reason, "unresolved": self.unresolved, "examiner": self.examiner,
                "findings": list(self.findings), "message_vi": self.message_vi,
                "reviewed_digest": self.reviewed_digest, "solution_digest": self.solution_digest,
                "attempt_status": self.attempt_status, "attempt_curriculum_status": self.attempt_curriculum_status,
                "carried_findings": self.carried_findings, "on_deleted_steps": list(self.on_deleted_steps)}

    @classmethod
    def from_record(cls, data: dict[str, Any]) -> Acceptance:
        return cls(reason=data["reason"], unresolved=data.get("unresolved"), examiner=data.get("examiner", "unknown"),
                   findings=tuple(data.get("findings") or ()), message_vi=data.get("message_vi"),
                   reviewed_digest=data.get("reviewed_digest"), solution_digest=data.get("solution_digest"),
                   attempt_status=data.get("attempt_status"),
                   attempt_curriculum_status=data.get("attempt_curriculum_status"),
                   carried_findings=int(data.get("carried_findings") or 0),
                   on_deleted_steps=tuple(data.get("on_deleted_steps") or ()))


# --- findings --------------------------------------------------------------------------------------------------

def blocking_issues(critique: Critique | None, carried: Iterable[CriticIssue] = ()) -> list[CriticIssue]:
    issues = [i for i in critique.issues if i.severity in BLOCKING_SEVERITIES] if critique else []
    return issues + [i for i in carried if i.severity in BLOCKING_SEVERITIES]


def blocking_findings(critique: Critique | None, defects: Sequence[str], carried: Iterable[CriticIssue] = ()
                      ) -> list[str]:
    """Every unresolved blocking mathematical finding, as text (empty: nothing known blocks the attempt)."""
    from ..agents.critic import issue_text

    return [issue_text(i) for i in blocking_issues(critique, carried)] + list(defects)


def _norm(label: str) -> str:
    return re.sub(r"[^0-9a-z]", "", label.lower())


def answers_established(solution_parts: Sequence[dict[str, Any]], verdicts: Sequence[dict[str, Any]],
                        evidence: Sequence[dict[str, Any]]) -> bool:
    """Is every answer of the attempt (proof parts excepted) confirmed exactly or exhaustively by a tool? A bounded
    search, sampled points or an attained value do not establish an answer."""
    kinds = {_norm(p.get("label", "")): p.get("answer_kind") for p in solution_parts}
    single = next(iter(kinds.values())) if len(kinds) == 1 else None
    answer_verdicts = [v for v in verdicts if kinds.get(_norm(v["label"]), single) != "proof"]
    if not answer_verdicts:
        # No tool verdict at all for an answer question: nothing is established.
        return all(kind == "proof" for kind in kinds.values()) and bool(kinds)
    for verdict in answer_verdicts:
        mine = [e for e in evidence if _norm(e.get("part", "")) == _norm(verdict["label"])]
        exact = any(e["outcome"] == "confirmed" and e["strength"] in ("exact", "exhaustive") for e in mine)
        if not exact or any(e["outcome"] == "refuted" for e in mine) or DISPLAY_MISMATCH_VI in verdict["reason_vi"]:
            return False
    return True


def _decide(*, solved: bool, status: str, findings: list[str], parts: Sequence[dict[str, Any]],
            verdicts: Sequence[dict[str, Any]], evidence: Sequence[dict[str, Any]], examiner: Examiner,
            reviewed_digest: str | None, solution_digest: str | None, curriculum_status: str | None,
            carried: int = 0, on_deleted_steps: Sequence[str] = ()) -> Acceptance:
    common: dict[str, Any] = {"examiner": examiner, "reviewed_digest": reviewed_digest,
                              "solution_digest": solution_digest, "attempt_status": status,
                              "attempt_curriculum_status": curriculum_status, "carried_findings": carried,
                              "on_deleted_steps": tuple(on_deleted_steps)}
    if not solved:
        return Acceptance("not_solved", **common)
    if status == "INCORRECT":
        return Acceptance("answer_refuted", "both", findings=tuple(findings),
                          message_vi=_MESSAGES[("answer_refuted", "answer")], **common)
    if findings:
        proof_only = bool(parts) and all(p.get("answer_kind") == "proof" for p in parts)
        if proof_only:
            unresolved: Unresolved = "proof"
            key = "proof"
        elif answers_established(parts, verdicts, evidence):
            unresolved, key = "proof", "checked_answer"
        else:
            unresolved, key = "both", "both"
        return Acceptance("blocking_findings", unresolved, findings=tuple(findings),
                          message_vi=_MESSAGES[("blocking_findings", key)], **common)
    if examiner != "reviewed" and quarantined(evidence):
        return Acceptance("unreviewed_quarantine", "both", message_vi=_MESSAGES[("unreviewed_quarantine", "both")],
                          **common)
    return Acceptance("accepted", **common)


def quarantined(evidence: Sequence[dict[str, Any]]) -> bool:
    """Did verification quarantine a template of this attempt (verification.grounding)?"""
    return any(isinstance(e.get("data"), dict) and e["data"].get("quarantined") is True for e in evidence)


def assess(*, solution: ModelSolution, status: str, verdicts: Sequence[PartVerdict], evidence: Sequence[EvidenceOut],
           critique: Critique | None, reviewed_digest: str | None, defects: Sequence[str],
           carried: Sequence[CriticIssue] = (), on_deleted_steps: Sequence[CriticIssue] = (),
           curriculum_status: str | None = None) -> Acceptance:
    """The decision for a live attempt (orchestrator), on the exact solution version that would be shown."""
    from ..agents.critic import issue_text
    from ..diagnostics.evidence import digest

    current = digest(solution)
    examiner: Examiner = "unavailable" if critique is None else (
        "reviewed" if reviewed_digest == current else "earlier_version")
    return _decide(solved=solution.solved, status=status,
                   findings=blocking_findings(critique, defects, carried),
                   parts=[p.model_dump() for p in solution.parts], verdicts=[v.model_dump() for v in verdicts],
                   evidence=[e.model_dump() for e in evidence], examiner=examiner, reviewed_digest=reviewed_digest,
                   solution_digest=current, curriculum_status=curriculum_status,
                   carried=len([i for i in carried if i.severity in BLOCKING_SEVERITIES]),
                   on_deleted_steps=[issue_text(i) for i in on_deleted_steps])


# --- stored results ---------------------------------------------------------------------------------------------

def _legacy(result: dict[str, Any], status: str | None, curriculum_status: str | None) -> Acceptance:
    """A row stored before this policy: its examiner findings survive only as the note on its verdicts."""
    solution = result.get("solution") or {}
    verdicts = result.get("verdicts") or []
    findings = []
    for verdict in verdicts:
        reason = verdict.get("reason_vi") or ""
        if REMAINING_ISSUES_NOTE in reason:
            findings.append(reason.split(REMAINING_ISSUES_NOTE, 1)[1].strip())
        findings.extend(m for m in DEFECT_MARKERS if m in reason)
    return _decide(solved=bool(solution.get("solved")), status=status or "UNVERIFIED", findings=findings,
                   parts=solution.get("parts") or [], verdicts=verdicts, evidence=result.get("evidence") or [],
                   examiner="unknown", reviewed_digest=None, solution_digest=None,
                   curriculum_status=curriculum_status)


def of_stored(result: dict[str, Any] | None, status: str | None, curriculum_status: str | None = None
              ) -> Acceptance | None:
    """The decision for a stored result (None while there is no result)."""
    if not result:
        return None
    record = result.get("acceptance")
    if isinstance(record, dict):
        return Acceptance.from_record(record)
    return _legacy(result, status, curriculum_status)


def withheld_result(result: dict[str, Any], decision: Acceptance) -> dict[str, Any]:
    """What is stored for a withheld attempt: a "not solved" lesson carrying the explanation, and the attempt itself
    (solution, verdicts, evidence, curriculum findings) kept under `withheld_attempt` as diagnostic evidence, never
    served to students."""
    kept = {k: result.get(k) for k in ("solution", "verdicts", "evidence", "curriculum_findings")}
    return {"solution": {"solved": False, "unsolved_reason_vi": decision.message_vi, "approach_vi": "",
                         "techniques": [], "parts": []},
            "verdicts": [], "evidence": [], "curriculum_findings": [], "hints": [],
            "formalization": result.get("formalization"), "acceptance": decision.record(), "withheld_attempt": kept}


@dataclass(frozen=True)
class Presented:
    """A stored solution as students may see it: `result` and the statuses with a withheld attempt replaced."""
    result: dict[str, Any]
    verification_status: str | None
    curriculum_status: str | None
    acceptance: Acceptance | None
    hints: list[dict[str, Any]] = field(default_factory=list)

    @property
    def trusted(self) -> bool:
        """May be used as a reference: shared through the cache, a source of hints, the tutor's model solution."""
        return self.acceptance is not None and self.acceptance.accepted


def presented(result: dict[str, Any] | None, verification_status: str | None,
              curriculum_status: str | None) -> Presented:
    """The one read path for stored solutions (API view, hints, cache, tutoring). New withheld rows are already stored
    in this form; older rows with known blocking findings are shown the same way, without rewriting them."""
    decision = of_stored(result, verification_status, curriculum_status)
    data = result or {}
    if decision is not None and decision.withheld and "withheld_attempt" not in data:
        data = withheld_result(data, decision)
    if decision is not None and decision.withheld:
        verification_status, curriculum_status = "UNSOLVED", "NOT_CHECKED"
    hints = list(data.get("hints") or []) if decision is not None and decision.accepted else []
    return Presented(data, verification_status, curriculum_status, decision, hints)
