from __future__ import annotations

import ssl
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from .config import Settings


def connect_args(settings: Settings) -> dict[str, Any]:
    """asyncpg arguments for verified TLS (CA + host name), when a CA is configured; else the URL decides."""
    if settings.database_ssl_root_cert is not None:
        return {"ssl": ssl.create_default_context(cafile=str(settings.database_ssl_root_cert))}
    if settings.database_ssl_root_cert_pem is not None:
        return {"ssl": ssl.create_default_context(cadata=settings.database_ssl_root_cert_pem.replace("\\n", "\n"))}
    return {}


class Database:
    def __init__(self, settings: Settings) -> None:
        self.engine: AsyncEngine = create_async_engine(
            settings.database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_pool_size,
            pool_pre_ping=True,
            connect_args=connect_args(settings),
        )
        self.sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)

    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.sessionmaker() as session:
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()
