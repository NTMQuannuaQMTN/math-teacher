"""Session-only retention: a guest's uploads, and everything made from them, live only as long as the guest session.

When it happens
- Ending the session (POST /auth/logout, "Kết thúc phiên và xoá dữ liệu" in the web app) revokes the token and
  purges the guest at once.
- A guest whose sessions have all expired or been revoked is purged by the worker's maintenance pass
  (`run_retention`, every 60 s while the service runs; Render Free sleeps when idle and the pass runs again on the
  next wake-up). An expired or revoked token is refused by the API, so nobody can open that data in the meantime.
- A guest with a queued or running job is skipped and purged on a later pass, once the job has ended, so a job never
  writes pages or crops into storage after its owner was deleted.

What a purge deletes
- Every object under `users/<id>/`: originals, page images and figure crops.
- The user row, which cascades (database ON DELETE CASCADE) to auth sessions, documents, pages, questions, assets,
  jobs, solutions, figures, tutoring sessions and messages, and solution access.
- OCR cache entries made from the user's pages, unless another remaining page has the same content.

What is kept
- The model-cost ledger (`llm_calls`): `user_id` becomes NULL; rows hold model, tokens, cost and timestamps, never
  the content. Daily budget totals. Rate-limit counters (keyed by user id or IP, dropped after a day).

Backstop: OCR cache rows older than SESSION_TTL_DAYS are dropped by the same pass, because no session that could
have produced them is still alive (this also covers rows whose key used an earlier OCR model).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import ColumnElement, delete, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from ..container import Container
from ..models import AuthSession, Document, DocumentPage, Job, OcrCacheEntry, User
from ..ocr.engine import cache_key
from .service import user_prefix

logger = logging.getLogger(__name__)

# The sweep treats a session as live until this long after it expired or was revoked, so a request that was
# authorised just before the end (e.g. an upload in flight) has finished before its owner is purged.
SWEEP_GRACE = timedelta(minutes=5)
SWEEP_BATCH = 50
ACTIVE_JOB_STATUSES = ("queued", "running")
# One user id, or the users.id column in a query over all users.
UserRef = InstrumentedAttribute[uuid.UUID] | uuid.UUID


@dataclass(frozen=True)
class PurgeOutcome:
    # purged | missing | live_session | active_jobs
    status: str
    objects_deleted: int = 0
    cache_entries_deleted: int = 0

    @property
    def purged(self) -> bool:
        return self.status == "purged"


def _live_session(user_id: UserRef, grace: timedelta) -> ColumnElement[bool]:
    return exists().where(
        AuthSession.user_id == user_id,
        or_(
            (AuthSession.revoked_at.is_(None)) & (AuthSession.expires_at > func.now() - grace),
            AuthSession.revoked_at > func.now() - grace,
        ),
    )


def _active_job(user_id: UserRef) -> ColumnElement[bool]:
    return exists().where(Job.owner_id == user_id, Job.status.in_(ACTIVE_JOB_STATUSES))


async def _blocker(session: AsyncSession, user_id: uuid.UUID, grace: timedelta) -> str | None:
    if await session.scalar(select(_live_session(user_id, grace))):
        return "live_session"
    if await session.scalar(select(_active_job(user_id))):
        return "active_jobs"
    return None


def _storage_prefix(user_id: uuid.UUID) -> str:
    # Trailing slash: an S3 prefix match must not reach another key that merely starts with the same characters.
    return f"{user_prefix(user_id)}/"


async def purge_user(c: Container, user_id: uuid.UUID, *, grace: timedelta = SWEEP_GRACE) -> PurgeOutcome:
    """Delete one user's stored files and rows, unless a session is still live or a job is still active.

    Order: files first, then the rows (in one transaction, with the user row locked and the conditions checked
    again), then files once more for anything written while the first pass ran. If the file deletion fails the rows
    stay, so the next pass finds the user again and retries."""
    async with c.db.sessionmaker() as session:
        if await session.get(User, user_id) is None:
            return PurgeOutcome("missing")
        blocker = await _blocker(session, user_id, grace)
        if blocker is not None:
            return PurgeOutcome(blocker)
    objects = await c.store.delete_prefix(_storage_prefix(user_id))

    cache_deleted = 0
    async with c.db.sessionmaker() as session, session.begin():
        if await session.scalar(select(User.id).where(User.id == user_id).with_for_update()) is None:
            return PurgeOutcome("missing", objects_deleted=objects)
        blocker = await _blocker(session, user_id, grace)
        if blocker is not None:
            return PurgeOutcome(blocker, objects_deleted=objects)
        hashes = set((await session.scalars(
            select(DocumentPage.sha256).join(Document, Document.id == DocumentPage.document_id)
            .where(Document.owner_id == user_id))).all())
        await session.execute(delete(User).where(User.id == user_id))
        if hashes and c.ocr is not None:
            shared = set((await session.scalars(
                select(DocumentPage.sha256).where(DocumentPage.sha256.in_(hashes)))).all())
            keys = [cache_key(sha, c.ocr.model_id) for sha in hashes - shared]
            if keys:
                result = await session.execute(delete(OcrCacheEntry).where(OcrCacheEntry.cache_key.in_(keys)))
                cache_deleted = int(getattr(result, "rowcount", 0) or 0)
    objects += await c.store.delete_prefix(_storage_prefix(user_id))
    logger.info("user_purged", extra={"purged_user_id": str(user_id), "objects": objects,
                                      "cache_entries": cache_deleted})
    return PurgeOutcome("purged", objects_deleted=objects, cache_entries_deleted=cache_deleted)


async def purge_expired_guests(c: Container, *, limit: int = SWEEP_BATCH, grace: timedelta = SWEEP_GRACE) -> int:
    """Purge up to `limit` guests that have no live session and no active job. Returns how many were purged."""
    async with c.db.sessionmaker() as session:
        ids = list((await session.scalars(
            select(User.id).where(User.kind == "guest", ~_live_session(User.id, grace), ~_active_job(User.id))
            .order_by(User.created_at).limit(limit))).all())
    purged = 0
    for user_id in ids:
        try:
            purged += (await purge_user(c, user_id, grace=grace)).purged
        except Exception:
            logger.exception("user_purge_failed", extra={"purged_user_id": str(user_id)})
    return purged


async def prune_ocr_cache(c: Container) -> int:
    """Drop OCR cache rows older than the longest session (the backstop described in the module docstring)."""
    cutoff = func.now() - timedelta(days=c.settings.session_ttl_days)
    async with c.db.sessionmaker() as session, session.begin():
        result = await session.execute(delete(OcrCacheEntry).where(OcrCacheEntry.created_at < cutoff))
    return int(getattr(result, "rowcount", 0) or 0)


async def run_retention(c: Container) -> tuple[int, int]:
    """One maintenance pass: (guests purged, OCR cache rows pruned)."""
    purged = await purge_expired_guests(c)
    pruned = await prune_ocr_cache(c)
    if purged or pruned:
        logger.info("retention_pass", extra={"guests_purged": purged, "ocr_cache_pruned": pruned})
    return purged, pruned
