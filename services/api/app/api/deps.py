from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..container import Container
from ..errors import FeatureDisabled, Unauthorized
from ..logging_setup import user_id_var
from ..security.access import AdminIdentity
from ..security.tokens import resolve_token
from ..solvers import release_gate


def get_container(request: Request) -> Container:
    container: Container = request.app.state.container
    return container


ContainerDep = Annotated[Container, Depends(get_container)]


async def get_session(c: ContainerDep) -> AsyncIterator[AsyncSession]:
    async with c.db.sessionmaker() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def bearer_token(authorization: Annotated[str | None, Header()] = None) -> str | None:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token else None


async def current_user(c: ContainerDep, session: SessionDep,
                       token: Annotated[str | None, Depends(bearer_token)]) -> uuid.UUID:
    if token is None:
        raise Unauthorized()
    user_id = await resolve_token(session, token)
    if user_id is None:
        raise Unauthorized("Phiên đăng nhập đã hết hạn. Hãy tải lại trang.")
    user_id_var.set(str(user_id))
    await c.rate_limiter.hit(f"req:{user_id}", c.settings.rate_limit_requests_per_minute, 60)
    return user_id


UserDep = Annotated[uuid.UUID, Depends(current_user)]


def invited_solving(c: ContainerDep, x_solving_invite: Annotated[str | None, Header(include_in_schema=False)] = None
                    ) -> bool:
    """Owner testing in the free preview while the release gate is closed: the web gateway says this browser holds a
    valid invite (apps/web/lib/server/invite.ts; RUNBOOK §11). The header counts only where GATEWAY_SECRET is set:
    the middleware (main.py) then already refused every caller but the gateway, which never forwards a visitor's own
    headers of this name. Every limit of a public solve still applies."""
    return (x_solving_invite == "1" and c.settings.deployment_profile == "free-preview"
            and c.settings.gateway_secret is not None)


InvitedDep = Annotated[bool, Depends(invited_solving)]


def require_solving(c: ContainerDep, invited: InvitedDep) -> None:
    """Solving, hints and full solutions: in the free preview only when PREVIEW_SOLVING_ENABLED=true and the release
    gate is open (solvers.release_gate), or for an invited tester (`invited_solving`). `details.gate` says why it is
    closed (operator diagnostics, no secrets)."""
    closed = release_gate.solving_closed(c.settings, c.gateway)
    if closed and not invited:
        raise FeatureDisabled(details={"gate": closed})


def require_tutoring(c: ContainerDep) -> None:
    """Figures ("Vẽ hình") and tutoring sessions: never in the free preview (Settings.tutoring_available)."""
    if not c.settings.tutoring_available:
        raise FeatureDisabled()


SOLVING = [Depends(require_solving)]
TUTORING = [Depends(require_tutoring)]


async def current_admin(
    c: ContainerDep,
    cf_access_jwt_assertion: Annotated[str | None, Header()] = None,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> AdminIdentity:
    return await c.access.verify(cf_access_jwt_assertion, x_admin_token)


AdminDep = Annotated[AdminIdentity, Depends(current_admin)]


def client_ip(request: Request) -> str | None:
    # CF-Connecting-IP is set by Cloudflare and forwarded by the web gateway. It is only trusted because
    # the gateway-secret middleware rejects requests that did not come through the gateway.
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else None)
