"""Preview solving (Phase 3, first slice): behind PREVIEW_SOLVING_ENABLED and the release gate, algebra/number
theory/combinatorics only, per-user and all-users daily limits checked before a job is queued, and one plain label
(verified / best effort) that never calls a solution of doubtful problem text verified."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from decimal import Decimal
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import func, select

from app.container import Container
from app.models import Job, Question, Solution, User
from app.solvers import release_gate
from app.solvers.schemas import PIPELINE_VERSION
from app.workers.queue import enqueue
from app.workers.runner import Worker
from tests.conftest import ScriptedProvider, new_user
from tests.test_api_documents import processed_document
from tests.test_api_solve import confirmed_question, drain
from tests.test_solving import FORMAL_REPLY, GOOD

Q = str(uuid.uuid4())
TUTORING_ROUTES = [
    ("GET", f"/api/v1/questions/{Q}/figure"), ("POST", f"/api/v1/questions/{Q}/figure"),
    ("GET", f"/api/v1/geometry/{Q}"), ("POST", "/api/v1/sessions"), ("GET", f"/api/v1/sessions/{Q}"),
    ("POST", f"/api/v1/sessions/{Q}/hint"), ("POST", f"/api/v1/sessions/{Q}/messages"),
    ("POST", f"/api/v1/sessions/{Q}/work-photo"),
]


def preview_settings(container: Container) -> None:
    s = container.settings
    s.deployment_profile = "free-preview"
    s.preview_solving_enabled = True
    # What the free-preview validator fills in (the test settings object was built for the default profile).
    s.rate_limit_solves_per_day = 3
    s.solving_daily_budget_sgd = Decimal("1.00")


@pytest.fixture
def closed(container: Container) -> Container:
    preview_settings(container)
    return container


@pytest.fixture
def opened(container: Container, monkeypatch: pytest.MonkeyPatch) -> Container:
    """The free preview with solving switched on and a gate record that matches this code, settings and models."""
    preview_settings(container)
    assert container.gateway is not None
    record = {"version": 1, "passed": True, "fingerprint": release_gate.fingerprint(),
              "pipeline_version": PIPELINE_VERSION, "settings": release_gate.solve_settings(container.settings),
              "models": release_gate.solve_models(container.gateway.catalog),
              "eval": {"run": "gate-test", "metrics": {
                  "items": 23, "provider_failure_rate": 0, "wrong_verified": 0, "wrong_lessons": 0,
                  "exact_answer_rate": 0.7, "step_correct_rate": 1.0, "p50_seconds": 100, "p90_seconds": 300,
                  "mean_cost_sgd": 0.08}},
              "human_review": {"reviewer": "test", "reviewed_on": "2027-01-01", "lessons": 10},
              "bar": asdict(release_gate.Bar())}
    monkeypatch.setattr(release_gate, "read_record", lambda path=release_gate.GATE_FILE: record)
    return container


async def test_a_closed_gate_refuses_solving_even_when_it_is_switched_on(
        closed: Container, client: httpx.AsyncClient, provider: ScriptedProvider, auth: dict[str, str]) -> None:
    q = await confirmed_question(client, closed, provider, auth)
    response = await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={})
    assert response.status_code == 403, response.text
    error = response.json()["error"]
    assert error["code"] == "feature_disabled" and error["details"]["gate"]  # the operator sees why
    async with closed.db.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Solution)) == 0


async def test_an_open_gate_solves_algebra_and_labels_an_exact_reviewed_answer_verified(
        opened: Container, client: httpx.AsyncClient, provider: ScriptedProvider, auth: dict[str, str]) -> None:
    q = await confirmed_question(client, opened, provider, auth)
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    assert (await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={})).status_code == 202
    await drain(opened)
    solution = (await client.get(f"/api/v1/questions/{q['id']}/solution", headers=auth)).json()
    assert solution["verification_status"] == "VERIFIED" and solution["examiner"] == "reviewed"
    assert solution["trust"] == "verified" and solution["trust_reasons"] == [] and solution["ocr_doubts"] == []


@pytest.mark.parametrize(("method", "path"), TUTORING_ROUTES)
async def test_figures_and_tutoring_stay_off_in_the_preview_even_with_solving_open(
        opened: Container, client: httpx.AsyncClient, auth: dict[str, str], method: str, path: str) -> None:
    response = await client.request(method, path, headers=auth, json={})
    assert response.status_code == 403 and response.json()["error"]["code"] == "feature_disabled"


async def test_geometry_is_not_solved_in_the_preview(opened: Container, client: httpx.AsyncClient,
                                                     provider: ScriptedProvider, auth: dict[str, str]) -> None:
    doc = await processed_document(client, opened, provider, auth)
    q5 = doc["questions"][4]  # type: ignore[index]
    assert q5["topics"] == ["geometry"]
    confirmed = await client.patch(f"/api/v1/questions/{q5['id']}", headers=auth,
                                   json={"expected_version": q5["version"], "review_status": "confirmed"})
    assert confirmed.status_code == 200, confirmed.text
    calls = len(provider.requests)
    response = await client.post(f"/api/v1/questions/{q5['id']}/solve", headers=auth, json={})
    assert response.status_code == 403 and response.json()["error"]["code"] == "topic_not_available"
    assert "hình học" in response.json()["error"]["message"]
    assert len(provider.requests) == calls  # no model call was started
    async with opened.db.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Job).where(Job.kind == "solve_question")) == 0


async def test_each_student_gets_a_daily_number_of_new_solves(opened: Container, client: httpx.AsyncClient,
                                                              provider: ScriptedProvider, auth: dict[str, str]) -> None:
    opened.settings.rate_limit_solves_per_day = 1
    q = await confirmed_question(client, opened, provider, auth)
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    assert (await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={})).status_code == 202
    await drain(opened)
    again = await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={"force": True})
    assert again.status_code == 429 and "tối đa 1 bài" in again.json()["error"]["message"]

    # A cached copy of a verified answer is not a new solve: another student gets it without using their limit.
    other = await new_user(client)
    q_other = await confirmed_question(client, opened, provider, other)
    cached = await client.post(f"/api/v1/questions/{q_other['id']}/solve", headers=other, json={})
    assert cached.status_code == 200 and cached.json()["cached"] is True
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    forced = await client.post(f"/api/v1/questions/{q_other['id']}/solve", headers=other, json={"force": True})
    assert forced.status_code == 202


async def test_the_daily_solving_allowance_refuses_before_anything_is_queued(
        opened: Container, client: httpx.AsyncClient, provider: ScriptedProvider, auth: dict[str, str]) -> None:
    opened.settings.solving_daily_budget_sgd = Decimal("0.50")  # QUESTION_BUDGET_SGD is 0.30
    opened.settings.rate_limit_solves_per_day = 1
    q = await confirmed_question(client, opened, provider, auth)

    other = await new_user(client)
    blocker = await confirmed_question(client, opened, provider, other)
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    # One solve queued (not yet run) counts at its full cap: 0.30 in flight + 0.30 for the next > 0.50.
    assert (await client.post(f"/api/v1/questions/{blocker['id']}/solve", headers=other, json={})).status_code == 202
    refused = await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={})
    assert refused.status_code == 402 and refused.json()["error"]["code"] == "solving_budget_exceeded"
    async with opened.db.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(Solution)) == 1

    # Once the queued solve has finished (spent well under its cap), the student can solve: the refusal did not use
    # up their own daily solve.
    await drain(opened)
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    assert (await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={})).status_code == 202


async def test_queued_jobs_follow_the_gate_and_the_preview_scope(closed: Container, provider: ScriptedProvider,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    async def queued(kind: str) -> uuid.UUID:
        async with closed.db.sessionmaker() as session:
            user = User(kind="guest")
            session.add(user)
            await session.flush()
            job = enqueue(session, kind=kind, owner_id=user.id, max_attempts=1,
                          payload={"solution_id": str(uuid.uuid4()), "figure_id": str(uuid.uuid4()),
                                   "question_id": str(uuid.uuid4())})
            await session.commit()
            return job.id

    async def status(job_id: uuid.UUID) -> tuple[str, str | None]:
        async with closed.db.sessionmaker() as session:
            row = await session.get(Job, job_id)
        assert row is not None
        return row.status, row.error_code

    solve = await queued("solve_question")
    assert await Worker(closed).run_one()
    assert await status(solve) == ("failed", "feature_disabled")  # switched on, but the gate is closed
    monkeypatch.setattr(release_gate, "problems", lambda *a, **k: [])
    figure = await queued("figure_question")
    assert await Worker(closed).run_one()
    assert await status(figure) == ("failed", "feature_disabled")  # figures are a later phase
    assert provider.requests == []


async def _with_ocr_doubt(client: httpx.AsyncClient, container: Container, provider: ScriptedProvider,
                          headers: dict[str, str]) -> dict[str, Any]:
    """Question 1 as if the OCR model had doubted part of it, then confirmed by the student without an edit."""
    doc = await processed_document(client, container, provider, headers)
    q1: dict[str, Any] = doc["questions"][0]  # type: ignore[index]
    async with container.db.sessionmaker() as session:
        row = await session.get(Question, uuid.UUID(q1["id"]))
        assert row is not None
        row.flags = [*row.flags, {"code": "model_uncertain", "severity": "warning",
                                  "message": "AI chưa chắc chắn ở: x^2 - 5x"}]
        await session.commit()
    response = await client.patch(f"/api/v1/questions/{q1['id']}", headers=headers,
                                  json={"expected_version": q1["version"], "review_status": "confirmed"})
    assert response.status_code == 200, response.text
    confirmed: dict[str, Any] = response.json()
    return confirmed


async def test_confirming_unchanged_text_keeps_the_ocr_doubt_and_the_solution_is_best_effort(
        container: Container, client: httpx.AsyncClient, provider: ScriptedProvider, auth: dict[str, str]) -> None:
    q = await _with_ocr_doubt(client, container, provider, auth)
    codes = {f["code"]: f for f in q["flags"]}
    assert "model_uncertain" not in codes and q["review_status"] == "confirmed"
    assert codes["ocr_doubt_confirmed"]["severity"] == "info" and "x^2 - 5x" in codes["ocr_doubt_confirmed"]["message"]

    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={})
    await drain(container)
    solution = (await client.get(f"/api/v1/questions/{q['id']}/solution", headers=auth)).json()
    assert solution["verification_status"] == "VERIFIED"  # the tools checked the answer to the text as confirmed
    assert solution["trust"] == "best_effort" and solution["trust_reasons"] == ["ocr_uncertain"]
    assert "x^2 - 5x" in solution["ocr_doubts"][0]

    # Editing the text settles the doubt (the student read it closely); the old solution is now about other text.
    edited = await client.patch(f"/api/v1/questions/{q['id']}", headers=auth,
                                json={"expected_version": q["version"], "latex": q["latex"] + " "})
    assert edited.status_code == 200
    assert "ocr_doubt_confirmed" in {f["code"] for f in edited.json()["flags"]}  # whitespace is not an edit
    edited = await client.patch(f"/api/v1/questions/{q['id']}", headers=auth,
                                json={"expected_version": edited.json()["version"],
                                      "latex": q["latex"].replace("6", "8")})
    assert "ocr_doubt_confirmed" not in {f["code"] for f in edited.json()["flags"]}
    solution = (await client.get(f"/api/v1/questions/{q['id']}/solution", headers=auth)).json()
    assert solution["trust"] == "best_effort" and solution["trust_reasons"] == ["question_changed"]


# --- Invite-only solving while the gate is closed (api.deps.invited_solving) ---

GATEWAY = {"X-Gateway-Secret": "g" * 40}
INVITED = {**GATEWAY, "X-Solving-Invite": "1"}


@pytest.fixture
def invite_only(closed: Container) -> Container:
    """The live preview: gate closed, PREVIEW_SOLVING_ENABLED off, reachable only through the web gateway."""
    closed.settings.preview_solving_enabled = False
    closed.settings.gateway_secret = SecretStr(GATEWAY["X-Gateway-Secret"])
    return closed


@pytest.fixture
def via_gateway(invite_only: Container, client: httpx.AsyncClient) -> httpx.AsyncClient:
    client.headers.update(GATEWAY)
    return client


async def test_an_invited_solve_runs_while_the_gate_is_closed_for_everyone_else(
        invite_only: Container, via_gateway: httpx.AsyncClient, provider: ScriptedProvider) -> None:
    auth = await new_user(via_gateway)
    q = await confirmed_question(via_gateway, invite_only, provider, auth)
    url = f"/api/v1/questions/{q['id']}"
    for headers in (auth, {**auth, "X-Solving-Invite": "0"}, {**auth, "X-Solving-Invite": ""}):
        assert (await via_gateway.post(f"{url}/solve", headers=headers, json={})).status_code == 403
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    invited = {**auth, **INVITED}
    assert (await via_gateway.post(f"{url}/solve", headers=invited, json={})).status_code == 202
    await drain(invite_only)
    solution = await via_gateway.get(f"{url}/solution", headers=invited)
    assert solution.status_code == 200 and solution.json()["status"] == "done"
    assert (await via_gateway.get(f"{url}/solution", headers=auth)).status_code == 403  # the invite is per request


async def test_the_invite_header_is_nothing_without_the_gateway_secret(
        invite_only: Container, client: httpx.AsyncClient) -> None:
    path = f"/api/v1/questions/{Q}/solution"
    direct = await client.get(path, headers={"X-Solving-Invite": "1"})
    assert direct.status_code == 403 and direct.json()["error"]["code"] == "forbidden"  # not from the gateway
    invite_only.settings.gateway_secret = None  # no secret configured: the header cannot be trusted
    open_api = await client.get(path, headers={"X-Solving-Invite": "1"})
    assert open_api.status_code == 403 and open_api.json()["error"]["code"] == "feature_disabled"


async def test_invited_solves_keep_the_daily_limits_and_never_open_figures(
        invite_only: Container, via_gateway: httpx.AsyncClient, provider: ScriptedProvider) -> None:
    auth = await new_user(via_gateway)
    invited = {**auth, **INVITED}
    q = await confirmed_question(via_gateway, invite_only, provider, auth)
    url = f"/api/v1/questions/{q['id']}"
    assert (await via_gateway.post(f"{url}/figure", headers=invited, json={})).status_code == 403
    invite_only.settings.solving_daily_budget_sgd = Decimal("0.20")  # under one question's 0.30
    refused = await via_gateway.post(f"{url}/solve", headers=invited, json={})
    assert refused.status_code == 402 and refused.json()["error"]["code"] == "solving_budget_exceeded"
    invite_only.settings.solving_daily_budget_sgd = Decimal("1.00")
    invite_only.settings.rate_limit_solves_per_day = 1
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    assert (await via_gateway.post(f"{url}/solve", headers=invited, json={})).status_code == 202
    await drain(invite_only)
    again = await via_gateway.post(f"{url}/solve", headers=invited, json={"force": True})
    assert again.status_code == 429
