"""Free preview scope: upload, OCR and review; solving only when switched on and the release gate is open
(test_preview_solving.py). Solving, hints, figures ("Vẽ hình") and tutoring are refused by the API itself (not only
hidden in the web build), and their jobs are never run, so no model spending can be started around the web app. Other
profiles keep them."""

from __future__ import annotations

import uuid

import httpx
import pytest

from app.container import Container
from app.models import Job
from app.workers.queue import enqueue
from app.workers.runner import Worker
from tests.conftest import ScriptedProvider
from tests.test_api_documents import processed_document

Q = str(uuid.uuid4())
SOLVING_ROUTES = [
    ("POST", f"/api/v1/questions/{Q}/solve"),
    ("GET", f"/api/v1/questions/{Q}/solution"),
    ("POST", f"/api/v1/questions/{Q}/hints/next"),
    ("POST", f"/api/v1/questions/{Q}/solution/reveal"),
    ("GET", f"/api/v1/questions/{Q}/figure"),
    ("POST", f"/api/v1/questions/{Q}/figure"),
    ("GET", f"/api/v1/geometry/{Q}"),
    ("POST", "/api/v1/sessions"),
    ("GET", f"/api/v1/sessions/{Q}"),
    ("POST", f"/api/v1/sessions/{Q}/hint"),
    ("POST", f"/api/v1/sessions/{Q}/messages"),
    ("POST", f"/api/v1/sessions/{Q}/work-photo"),
]


@pytest.fixture
def preview(container: Container) -> Container:
    container.settings.deployment_profile = "free-preview"
    return container


@pytest.mark.parametrize(("method", "path"), SOLVING_ROUTES)
async def test_solving_routes_are_refused_in_the_preview(preview: Container, client: httpx.AsyncClient,
                                                         auth: dict[str, str], method: str, path: str) -> None:
    response = await client.request(method, path, headers=auth, json={})
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "feature_disabled"


def test_every_gated_route_is_listed() -> None:
    from fastapi.routing import APIRoute

    from app.api.deps import require_solving, require_tutoring
    from app.api.v1.routes import router

    gated = {(method, route.path) for route in router.routes if isinstance(route, APIRoute)
             and {require_solving, require_tutoring} & {d.call for d in route.dependant.dependencies}
             for method in route.methods}
    listed = {(m, p.replace(Q, "{question_id}")) for m, p in SOLVING_ROUTES}
    normalise = {"{figure_id}": "{question_id}", "{session_id}": "{question_id}"}

    def norm(path: str) -> str:
        for k, v in normalise.items():
            path = path.replace(k, v)
        return path

    assert {(m, norm(p)) for m, p in gated} == listed


async def test_upload_ocr_and_review_still_work_in_the_preview(preview: Container, client: httpx.AsyncClient,
                                                               provider: ScriptedProvider,
                                                               auth: dict[str, str]) -> None:
    doc = await processed_document(client, preview, provider, auth)
    assert doc["status"] == "needs_review"
    question = doc["questions"][0]  # type: ignore[index]
    response = await client.get(f"/api/v1/questions/{question['id']}", headers=auth)
    assert response.status_code == 200


@pytest.mark.parametrize("kind", ["solve_question", "figure_question"])
async def test_queued_solving_jobs_are_not_run_in_the_preview(preview: Container, provider: ScriptedProvider,
                                                              kind: str) -> None:
    from app.models import User

    async with preview.db.sessionmaker() as session:
        user = User(kind="guest")
        session.add(user)
        await session.flush()
        job = enqueue(session, kind=kind, owner_id=user.id, max_attempts=1,
                      payload={"solution_id": str(uuid.uuid4()), "figure_id": str(uuid.uuid4()),
                               "question_id": str(uuid.uuid4())})
        await session.commit()
        job_id = job.id
    assert await Worker(preview).run_one()
    async with preview.db.sessionmaker() as session:
        row = await session.get(Job, job_id)
    assert row is not None and row.status == "failed" and row.error_code == "feature_disabled"
    assert provider.requests == []


async def test_solving_stays_available_outside_the_preview_or_when_enabled(container: Container) -> None:
    assert container.settings.solving_available and container.settings.tutoring_available  # default profile
    container.settings.deployment_profile = "free-preview"
    assert not container.settings.solving_available
    container.settings.preview_solving_enabled = True
    assert container.settings.solving_available  # switched on; the release gate still decides (test_preview_solving)
    assert not container.settings.tutoring_available  # figures and tutoring: later phases
