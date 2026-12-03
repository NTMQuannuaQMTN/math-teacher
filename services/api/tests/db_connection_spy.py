"""Pytest plugin for tests/test_db_target_guard.py, loaded only in a child pytest (`-p tests.db_connection_spy`).

Before conftest.py is imported, it replaces every way a test session could reach a database server — SQLAlchemy
`create_async_engine`, `asyncpg.connect` and `socket.socket.connect`/`connect_ex` — with spies that append one JSON
line per attempt to the file named by DB_GUARD_SPY_LOG and then raise, so nothing is ever connected even if the
guard were broken. The parent test reads the log: no line means no engine was built and no connection attempted.
"""

from __future__ import annotations

import json
import os
import socket
from typing import Any, NoReturn

import asyncpg  # type: ignore[import-untyped]
import sqlalchemy.ext.asyncio as sa_asyncio

LOG = os.environ["DB_GUARD_SPY_LOG"]


class SpyBlocked(RuntimeError):
    pass


def _record(kind: str, detail: str) -> NoReturn:
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": kind, "detail": detail}) + "\n")
    raise SpyBlocked(f"connection spy blocked {kind}")


def _engine(*args: Any, **kwargs: Any) -> NoReturn:
    _record("create_async_engine", "")


async def _asyncpg_connect(*args: Any, **kwargs: Any) -> NoReturn:
    _record("asyncpg.connect", "")


def _address(address: Any) -> str:
    if isinstance(address, tuple) and len(address) >= 2:
        return f"{address[0]}:{address[1]}"  # host and port only, never credentials (sockets carry none)
    return "non-inet"


def _connect(self: socket.socket, address: Any) -> NoReturn:
    _record("socket.connect", _address(address))


def _connect_ex(self: socket.socket, address: Any) -> NoReturn:
    _record("socket.connect_ex", _address(address))


sa_asyncio.create_async_engine = _engine
asyncpg.connect = _asyncpg_connect
socket.socket.connect = _connect  # type: ignore[method-assign,assignment]
socket.socket.connect_ex = _connect_ex  # type: ignore[method-assign,assignment]
