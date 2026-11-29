"""Acceptance policy (app/verification/acceptance.py) on SYNTHETIC cases: scripted model replies through the real
gateway, orchestrator, tools, solve job, cache, hints, tutoring and API. The captured live cases are replayed in
tests/test_acceptance_replay.py.
"""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy.orm.attributes import flag_modified

from app.agents.orchestrator import SolveInput, mark_remaining_issues, repeated_steps
from app.container import Container
from app.diagnostics.evidence import digest
from app.models import Solution
from app.providers.base import ChatRequest, ChatResult, Usage
from app.verification import acceptance
from app.verification.tables import table_defects
from tests.conftest import ScriptedProvider, new_user
from tests.test_api_solve import confirmed_question, drain
from tests.test_solving import FORMAL_REPLY, GOOD, orchestrator, part, reply, solution


def critique(*issues: tuple[str, int | None]) -> str:
    """An examiner reply: (severity, step) per issue."""
    return json.dumps({"verdict": "has_issues" if issues else "correct", "confidence": 0.8, "issues": [
        {"part": "", "step": step, "severity": severity, "explanation_vi": f"Lỗi {severity} ở bước {step}."}
        for severity, step in issues]}, ensure_ascii=False)


THREE_STEPS = reply(solution({**part(solutions=[{"x": "2"}, {"x": "3"}]), "steps": [
    "Ta có $x^2-5x+6=(x-2)(x-3)$. Chờ đã.", "Suy ra $x-2=0$ hoặc $x-3=0$.", "Vậy $x=2$ hoặc $x=3$."]}).model_dump())


def edit(decisions: list[dict[str, Any]]) -> Any:
    def make(request: ChatRequest) -> ChatResult:
        content = json.dumps({"approach_remove": [], "parts": [{"label": "", "decisions": decisions}]})
        return ChatResult(content=content, model=request.model, usage=Usage(prompt_tokens=100, completion_tokens=20),
                          finish_reason="stop", latency_ms=1)
    return make


def schemas(provider: ScriptedProvider) -> list[str | None]:
    return [r.schema_name for r in provider.requests]


async def solve(container: Container, **kwargs: Any) -> Any:
    return await orchestrator(container, **kwargs).run_solve(SolveInput("Giải $x^2-5x+6=0$.", ["algebra"], None))


# --- 2. an exactly checked answer whose explanation has a blocking error ------------------------------------

async def test_a_verified_answer_with_a_blocking_error_is_withheld(container: Container,
                                                                   provider: ScriptedProvider) -> None:
    provider.critique_reply = None
    for r in (FORMAL_REPLY, GOOD, critique(("error", 1))):
        provider.push(r)
    outcome = await solve(container, max_revisions=0)
    decision = outcome.acceptance
    assert decision is not None and decision.reason == "blocking_findings" and decision.unresolved == "proof"
    assert decision.attempt_status == "VERIFIED"  # decided before the findings were written into the verdicts
    assert decision.message_vi and decision.message_vi.startswith("Đáp số đã được công cụ kiểm tra")
    assert "hints" not in schemas(provider) and outcome.hints == []
    assert outcome.best is not None and outcome.best.status == "PARTIALLY_VERIFIED"  # unchanged marking


# --- 4. a presentation-only note never blocks --------------------------------------------------------------

async def test_a_presentation_note_does_not_block(container: Container, provider: ScriptedProvider) -> None:
    provider.critique_reply = None
    for r in (FORMAL_REPLY, GOOD, critique(("presentation", 1))):
        provider.push(r)
    outcome = await solve(container, max_revisions=0)
    assert outcome.acceptance is not None and outcome.acceptance.accepted
    assert outcome.acceptance.examiner == "reviewed" and outcome.best.status == "VERIFIED"
    assert outcome.hints and "hints" in schemas(provider)


# --- 5. no examiner: accepted on the tools alone, and said so -----------------------------------------------

async def test_an_unavailable_examiner_keeps_the_uncertainty_visible(container: Container,
                                                                     provider: ScriptedProvider) -> None:
    provider.critique_reply = None
    for r in (FORMAL_REPLY, GOOD, "nope", "nope", "nope", "nope"):  # 2 examiner tries × (reply + one repair)
        provider.push(r)
    outcome = await solve(container, max_revisions=0)
    assert outcome.best is not None and outcome.best.critique is None
    assert outcome.acceptance is not None and outcome.acceptance.accepted
    assert outcome.acceptance.examiner == "unavailable"
    assert outcome.best.status == "VERIFIED"  # the tool label is neither raised nor lowered by a missing examiner


# --- 6. an acceptable attempt is kept over a later rejected revision ---------------------------------------

async def test_an_earlier_acceptable_attempt_beats_a_rejected_revision(container: Container,
                                                                       provider: ScriptedProvider) -> None:
    provider.critique_reply = None
    for r in (FORMAL_REPLY, GOOD, critique(("presentation", 1)), GOOD, critique(("error", 1))):
        provider.push(r)
    outcome = await solve(container, max_revisions=1)
    assert outcome.attempts == 2
    assert outcome.acceptance is not None and outcome.acceptance.accepted
    assert outcome.best is not None and outcome.best.critique is not None
    assert [i.severity for i in outcome.best.critique.issues] == ["presentation"]  # attempt 1, not the revision
    assert outcome.hints


# --- 7. edits: findings follow the exact version, and an edit never clears one ------------------------------

async def test_a_finding_on_kept_text_survives_the_edit(container: Container, provider: ScriptedProvider) -> None:
    """The edit trims step 1; the flagged step 2 is unchanged. The examiner's re-read of the edited text happens to
    be clean, but an edit cannot repair mathematics: the finding is carried and the attempt stays withheld."""
    provider.critique_reply = None
    provider.edit_reply = edit([{"step": 1, "action": "trim", "remove": [" Chờ đã."]}])
    for r in (FORMAL_REPLY, THREE_STEPS, critique(("error", 2)), critique()):
        provider.push(r)
    outcome = await solve(container, max_revisions=0)
    best = outcome.best
    assert best is not None and best.solution.parts[0].steps[0] == "Ta có $x^2-5x+6=(x-2)(x-3)$."  # edit applied
    decision = outcome.acceptance
    assert decision is not None and decision.reason == "blocking_findings" and decision.carried_findings == 1
    assert decision.examiner == "reviewed" and decision.solution_digest == digest(best.solution)
    assert best.reviewed_digest == digest(best.solution)  # the fresh review is of the edited text
    assert [(i.severity, i.step) for i in best.carried] == [("error", 2)]
    assert "hints" not in schemas(provider)


SCRATCH_STEP = reply(solution({**part(solutions=[{"x": "2"}, {"x": "3"}]), "steps": [
    "Ta có $x^2-5x+6=(x-2)(x-3)$.", "Chờ đã, thử lại: $x=1$ cho $1-5+6=0$.",
    "Suy ra $x-2=0$ hoặc $x-3=0$.", "Vậy $x=2$ hoặc $x=3$."]}).model_dump())


async def test_a_finding_on_a_deleted_step_is_recorded_and_the_reread_decides(container: Container,
                                                                             provider: ScriptedProvider) -> None:
    """Step 2 is abandoned scratch work with a false claim; the examiner flags it, the editor deletes it, and the
    re-read of the exact edited text finds nothing: accepted, with the finding kept in the record."""
    provider.critique_reply = None
    provider.edit_reply = edit([{"step": 2, "action": "delete"}])
    for r in (FORMAL_REPLY, SCRATCH_STEP, critique(("error", 2)), critique()):
        provider.push(r)
    outcome = await solve(container, max_revisions=0)
    best = outcome.best
    assert best is not None and len(best.solution.parts[0].steps) == 3  # the scratch step is gone
    decision = outcome.acceptance
    assert decision is not None and decision.accepted and decision.examiner == "reviewed"
    assert len(decision.on_deleted_steps) == 1 and "bước 2" in decision.on_deleted_steps[0]
    assert decision.record()["on_deleted_steps"] == list(decision.on_deleted_steps)


async def test_an_edit_the_examiner_did_not_reread_is_labelled_so(container: Container,
                                                                  provider: ScriptedProvider) -> None:
    provider.critique_reply = None
    provider.edit_reply = edit([{"step": 1, "action": "trim", "remove": [" Chờ đã."]}])
    for r in (FORMAL_REPLY, THREE_STEPS, critique(), "nope", "nope", "nope", "nope"):  # the re-read fails
        provider.push(r)
    outcome = await solve(container, max_revisions=0)
    best = outcome.best
    assert best is not None and best.solution.parts[0].steps[0] == "Ta có $x^2-5x+6=(x-2)(x-3)$."
    assert outcome.acceptance is not None and outcome.acceptance.accepted
    assert outcome.acceptance.examiner == "earlier_version"  # the examiner read the text before the trim
    assert best.reviewed_digest != digest(best.solution)


# --- 8. revisions or budget exhausted with no acceptable attempt -------------------------------------------

@pytest.mark.parametrize("limit", ["revisions", "budget"])
async def test_no_acceptable_attempt_ends_withheld(container: Container, provider: ScriptedProvider,
                                                   limit: str) -> None:
    provider.critique_reply = None
    for r in (FORMAL_REPLY, GOOD, critique(("gap", 1)), GOOD, critique(("error", 1))):
        provider.push(r)
    kwargs: dict[str, Any] = {"max_revisions": 1} if limit == "revisions" else {
        "max_revisions": 4, "question_budget_sgd": Decimal("0.000001")}
    outcome = await solve(container, **kwargs)
    assert outcome.attempts == (2 if limit == "revisions" else 1)
    if limit == "budget":
        assert any(t.get("skipped") == "question_budget" for t in outcome.trace)
    assert outcome.acceptance is not None and outcome.acceptance.withheld and outcome.hints == []


# --- 9. a withheld result through the job, API, hints, cache and tutoring ----------------------------------

async def test_a_withheld_result_is_not_a_lesson_anywhere(client: httpx.AsyncClient, container: Container,
                                                          provider: ScriptedProvider, auth: dict[str, str]) -> None:
    container.settings.solve_max_revisions = 0
    q = await confirmed_question(client, container, provider, auth)
    provider.critique_reply = None
    for r in (FORMAL_REPLY, GOOD, critique(("error", 1))):
        provider.push(r)
    await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={})
    await drain(container)
    url = f"/api/v1/questions/{q['id']}"

    view = (await client.get(f"{url}/solution", headers=auth)).json()
    assert view["status"] == "done" and view["acceptance"] == "withheld" and view["unresolved"] == "proof"
    assert view["verification_status"] == "UNSOLVED" and view["curriculum_status"] == "NOT_CHECKED"
    assert view["solved"] is False and view["hints_total"] == 0 and view["examiner"] is None
    assert view["unsolved_reason_vi"].startswith("Đáp số đã được công cụ kiểm tra")
    assert (await client.post(f"{url}/hints/next", headers=auth)).json()["error"]["code"] == "no_more_hints"
    shown = (await client.post(f"{url}/solution/reveal", headers=auth)).json()
    assert shown["parts"] == [] and shown["approach_vi"] in ("", None) and shown["evidence"] == []
    tutoring = await client.post("/api/v1/sessions", headers=auth, json={"question_id": q["id"]})
    assert tutoring.status_code == 409

    other = await new_user(client)  # same paper: the withheld result is not shared
    q_other = await confirmed_question(client, container, provider, other)
    provider.critique_reply = json.dumps({"verdict": "correct", "issues": [], "confidence": 0.9})
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    response = await client.post(f"/api/v1/questions/{q_other['id']}/solve", headers=other, json={})
    assert response.status_code == 202 and response.json()["cached"] is False


async def test_older_rows_are_read_through_the_same_policy_without_rewriting(
        client: httpx.AsyncClient, container: Container, provider: ScriptedProvider, auth: dict[str, str]) -> None:
    """A row stored before the policy (no acceptance record) whose verdict carries the examiner note is withheld
    when read, its hints are not served, it is not shared and the tutor will not use it; the row is not modified."""
    container.settings.solve_max_revisions = 0
    q = await confirmed_question(client, container, provider, auth)
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={})
    await drain(container)
    session_before = await client.post("/api/v1/sessions", headers=auth, json={"question_id": q["id"]})
    assert session_before.status_code == 201  # accepted: tutoring works
    view = (await client.get(f"/api/v1/questions/{q['id']}/solution", headers=auth)).json()
    async with container.db.sessionmaker() as db:  # turn it into a pre-policy row with an unresolved finding
        row = await db.get(Solution, uuid.UUID(view["id"]))
        assert row is not None and row.result is not None
        legacy = dict(row.result)
        legacy.pop("acceptance")
        legacy["verdicts"] = [{**legacy["verdicts"][0], "status": "PARTIALLY_VERIFIED", "reason_vi":
                               legacy["verdicts"][0]["reason_vi"] + acceptance.REMAINING_ISSUES_NOTE + "Sai (bước 1)."}]
        row.result, row.verification_status = legacy, "PARTIALLY_VERIFIED"
        flag_modified(row, "result")
        await db.commit()

    view = (await client.get(f"/api/v1/questions/{q['id']}/solution", headers=auth)).json()
    assert view["acceptance"] == "withheld" and view["hints_total"] == 0 and view["solved"] is False
    assert view["unresolved"] == "proof"  # the exact check of x = 2, 3 is in the stored evidence
    assert (await client.post(f"/api/v1/sessions/{session_before.json()['id']}/messages", headers=auth,
                              json={"content": "$x=2$"})).status_code == 409
    other = await new_user(client)
    q_other = await confirmed_question(client, container, provider, other)
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    response = await client.post(f"/api/v1/questions/{q_other['id']}/solve", headers=other, json={})
    assert response.status_code == 202 and response.json()["cached"] is False
    async with container.db.sessionmaker() as db:
        row = await db.get(Solution, uuid.UUID(view["id"]))
        assert row is not None and row.result == legacy and row.verification_status == "PARTIALLY_VERIFIED"


async def test_an_accepted_older_row_is_still_shared(client: httpx.AsyncClient, container: Container,
                                                     provider: ScriptedProvider, auth: dict[str, str]) -> None:
    q = await confirmed_question(client, container, provider, auth)
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={})
    await drain(container)
    view = (await client.get(f"/api/v1/questions/{q['id']}/solution", headers=auth)).json()
    async with container.db.sessionmaker() as db:
        row = await db.get(Solution, uuid.UUID(view["id"]))
        assert row is not None and row.result is not None
        row.result = {k: v for k, v in row.result.items() if k != "acceptance"}
        await db.commit()
    other = await new_user(client)
    q_other = await confirmed_question(client, container, provider, other)
    response = await client.post(f"/api/v1/questions/{q_other['id']}/solve", headers=other, json={})
    assert response.status_code == 200 and response.json()["cached"] is True
    assert response.json()["solution"]["acceptance"] == "accepted" and response.json()["solution"]["hints_total"] == 3


# --- the policy itself ---------------------------------------------------------------------------------------

def test_the_markers_for_older_rows_match_what_the_code_writes() -> None:
    looping = solution({**part(solutions=[{"x": "2"}]), "steps": ["Ta xét lại phương trình đã cho một lần nữa."] * 3})
    assert repeated_steps(looping)[0].startswith(acceptance.DEFECT_MARKERS[0])
    table = solution({**part(solutions=[{"x": "2"}]), "steps": [
        "$\\begin{array}{c|c|c} n \\bmod 3 & 0 & 1 \\\\ \\hline n^2 \\bmod 3 & 0 & 2 \\end{array}$"]})
    defects = table_defects(table)
    assert defects and acceptance.DEFECT_MARKERS[1] in defects[0]


def test_mark_remaining_issues_writes_the_note_the_policy_reads() -> None:
    from app.agents.critic import Critique
    from app.agents.orchestrator import Attempt
    from app.solvers.schemas import EvidenceOut, PartVerdict

    attempt = Attempt(solution(part(solutions=[{"x": "2"}, {"x": "3"}])),
                      [PartVerdict(label="", status="VERIFIED", reason_vi="Giải bằng SymPy.")],
                      [EvidenceOut(part="", source="formalization", kind="solutions", outcome="confirmed",
                                   strength="exact", detail="ok")], "VERIFIED", None,
                      Critique.model_validate(json.loads(critique(("gap", 1)))))
    live = attempt.acceptance()
    mark_remaining_issues(attempt)
    stored = acceptance.of_stored({"solution": attempt.solution.model_dump(), "verdicts": [
        v.model_dump() for v in attempt.verdicts], "evidence": [e.model_dump() for e in attempt.evidence]},
        attempt.status)
    assert stored is not None and (stored.reason, stored.unresolved) == (live.reason, live.unresolved) == (
        "blocking_findings", "proof")


@pytest.mark.parametrize(("strength", "unresolved"), [("exact", "proof"), ("exhaustive", "proof"),
                                                      ("bounded", "both"), ("sampled", "both")])
def test_only_an_exact_or_exhaustive_check_establishes_the_answer(strength: str, unresolved: str) -> None:
    result = {"solution": solution(part(value="8", kind="value")).model_dump(),
              "verdicts": [{"label": "", "status": "PARTIALLY_VERIFIED",
                            "reason_vi": "x" + acceptance.REMAINING_ISSUES_NOTE + "Thiếu lập luận (bước 2)."}],
              "evidence": [{"part": "", "outcome": "confirmed", "strength": strength}]}
    decision = acceptance.of_stored(result, "PARTIALLY_VERIFIED")
    assert decision is not None and decision.withheld and decision.unresolved == unresolved


def test_labels_alone_never_decide() -> None:
    for status in ("PARTIALLY_VERIFIED", "UNVERIFIED", "VERIFIED"):
        clean = {"solution": solution(part(value="8", kind="value")).model_dump(),
                 "verdicts": [{"label": "", "status": status, "reason_vi": "Tìm kiếm trong [1, 60]."}],
                 "evidence": []}
        decision = acceptance.of_stored(clean, status)
        assert decision is not None and decision.accepted


def test_student_messages_fit_the_stored_field() -> None:
    for message in acceptance._MESSAGES.values():
        assert len(message) <= 500  # ModelSolution.unsolved_reason_vi
