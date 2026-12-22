"""Session-only uploads (app/documents/retention.py): ending or outliving the guest session deletes the uploads and
everything derived from them: stored files, rows and OCR cache entries. Only the anonymous cost ledger remains."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import func, select, update

from app.container import Container
from app.documents.retention import purge_expired_guests, purge_user, run_retention
from app.models import (
    Asset,
    AuthSession,
    Document,
    DocumentPage,
    Job,
    LlmCall,
    OcrCacheEntry,
    Question,
    User,
)
from app.workers.runner import Worker
from tests.conftest import ScriptedProvider, new_user
from tests.test_api_documents import drain, processed_document, upload


async def _user_id(client: httpx.AsyncClient, headers: dict[str, str]) -> uuid.UUID:
    return uuid.UUID((await client.get("/api/v1/auth/me", headers=headers)).json()["user_id"])


async def _owned_rows(c: Container, user_id: uuid.UUID) -> dict[str, int]:
    async with c.db.sessionmaker() as session:
        async def count(model: type, column: object) -> int:
            return int(await session.scalar(select(func.count()).select_from(model).where(column == user_id)) or 0)

        pages = int(await session.scalar(
            select(func.count()).select_from(DocumentPage).join(Document, Document.id == DocumentPage.document_id)
            .where(Document.owner_id == user_id)) or 0)
        return {"users": await count(User, User.id), "sessions": await count(AuthSession, AuthSession.user_id),
                "documents": await count(Document, Document.owner_id), "pages": pages,
                "questions": await count(Question, Question.owner_id), "assets": await count(Asset, Asset.owner_id),
                "jobs": await count(Job, Job.owner_id)}


def _files(c: Container, user_id: uuid.UUID) -> list[str]:
    root = c.settings.storage_local_dir / "users" / str(user_id)
    return sorted(str(p) for p in root.rglob("*") if p.is_file()) if root.exists() else []


async def _cache_rows(c: Container) -> int:
    async with c.db.sessionmaker() as session:
        return int(await session.scalar(select(func.count()).select_from(OcrCacheEntry)) or 0)


async def test_ending_the_session_deletes_uploads_and_everything_derived(
        client: httpx.AsyncClient, container: Container, provider: ScriptedProvider, auth: dict[str, str]) -> None:
    await processed_document(client, container, provider, auth)
    user_id = await _user_id(client, auth)
    before = await _owned_rows(container, user_id)
    assert before["documents"] == 1 and before["pages"] == 2 and before["questions"] == 5 and before["jobs"] == 1
    assert _files(container, user_id)  # original + page images
    assert await _cache_rows(container) == 2
    async with container.db.sessionmaker() as session:
        assert await session.scalar(select(func.count()).select_from(LlmCall).where(LlmCall.user_id == user_id)) == 2

    assert (await client.post("/api/v1/auth/logout", headers=auth)).status_code == 204

    assert await _owned_rows(container, user_id) == dict.fromkeys(before, 0)
    assert _files(container, user_id) == []
    assert await _cache_rows(container) == 0
    async with container.db.sessionmaker() as session:
        ledger = (await session.scalars(select(LlmCall))).all()
    # The cost ledger stays for budget control, without any link to the deleted guest.
    assert len(ledger) == 2 and all(row.user_id is None for row in ledger)
    assert (await client.get("/api/v1/documents", headers=auth)).status_code == 401


async def test_ending_one_session_leaves_other_guests_and_shared_cache(
        client: httpx.AsyncClient, container: Container, provider: ScriptedProvider, auth: dict[str, str]) -> None:
    await processed_document(client, container, provider, auth)
    other = await new_user(client)
    response = await upload(client, other)  # same file: served from the OCR cache, no model call
    assert response.status_code == 202
    await drain(container)
    other_id = await _user_id(client, other)
    other_before = await _owned_rows(container, other_id)
    other_files = _files(container, other_id)
    assert len(provider.requests) == 2 and other_before["pages"] == 2 and other_files

    assert (await client.post("/api/v1/auth/logout", headers=auth)).status_code == 204
    assert await _owned_rows(container, other_id) == other_before
    assert _files(container, other_id) == other_files
    assert await _cache_rows(container) == 2  # still made from pages the other guest keeps

    assert (await client.post("/api/v1/auth/logout", headers=other)).status_code == 204
    assert await _cache_rows(container) == 0


async def test_expired_session_is_purged_by_the_maintenance_pass(
        client: httpx.AsyncClient, container: Container, provider: ScriptedProvider, auth: dict[str, str]) -> None:
    await processed_document(client, container, provider, auth)
    user_id = await _user_id(client, auth)
    keep = await new_user(client)
    keep_id = await _user_id(client, keep)

    async def expire(ago: timedelta) -> None:
        async with container.db.sessionmaker() as session:
            await session.execute(update(AuthSession).where(AuthSession.user_id == user_id)
                                  .values(expires_at=datetime.now(UTC) - ago))
            await session.commit()

    await expire(timedelta(minutes=1))  # inside the grace period: a request may still be in flight
    await Worker(container).maintenance_once()
    assert (await _owned_rows(container, user_id))["documents"] == 1

    await expire(timedelta(hours=1))
    await Worker(container).maintenance_once()
    assert (await _owned_rows(container, user_id))["users"] == 0
    assert _files(container, user_id) == []
    assert (await _owned_rows(container, keep_id))["users"] == 1  # live sessions are never touched


async def test_purge_waits_for_a_running_job(client: httpx.AsyncClient, container: Container,
                                             provider: ScriptedProvider, auth: dict[str, str]) -> None:
    from tests.conftest import ocr_reply
    from tests.test_api_documents import recorded

    provider.push(ocr_reply(recorded("synthetic_page1")))
    provider.push(ocr_reply(recorded("synthetic_page2")))
    container.settings.ocr_page_concurrency = 1
    assert (await upload(client, auth)).status_code == 202  # OCR job queued, not run yet
    user_id = await _user_id(client, auth)

    assert (await client.post("/api/v1/auth/logout", headers=auth)).status_code == 204
    # The job would write pages into storage after a purge, so the purge waits; the token is already refused.
    assert (await _owned_rows(container, user_id))["documents"] == 1
    assert (await client.get("/api/v1/documents", headers=auth)).status_code == 401
    assert (await purge_user(container, user_id)).status == "live_session"  # revoked just now: grace period
    assert (await purge_expired_guests(container, grace=timedelta(0))) == 0  # job still queued

    await drain(container)
    assert (await purge_expired_guests(container, grace=timedelta(0))) == 1
    assert await _owned_rows(container, user_id) == dict.fromkeys(await _owned_rows(container, user_id), 0)
    assert _files(container, user_id) == []
    assert await _cache_rows(container) == 0


async def test_logout_without_or_with_unknown_token_is_harmless(client: httpx.AsyncClient, container: Container,
                                                                auth: dict[str, str]) -> None:
    user_id = await _user_id(client, auth)
    assert (await client.post("/api/v1/auth/logout")).status_code == 204
    assert (await client.post("/api/v1/auth/logout", headers={"Authorization": "Bearer mts_unknown"})).status_code \
        == 204
    assert (await _owned_rows(container, user_id))["users"] == 1


async def test_old_ocr_cache_rows_are_pruned(client: httpx.AsyncClient, container: Container,
                                             provider: ScriptedProvider, auth: dict[str, str]) -> None:
    await processed_document(client, container, provider, auth)
    async with container.db.sessionmaker() as session:
        key = await session.scalar(select(OcrCacheEntry.cache_key).limit(1))
        await session.execute(update(OcrCacheEntry).where(OcrCacheEntry.cache_key == key).values(
            created_at=func.now() - timedelta(days=container.settings.session_ttl_days, minutes=1)))
        await session.commit()
    assert await run_retention(container) == (0, 1)
    assert await _cache_rows(container) == 1
