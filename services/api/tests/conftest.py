"""Test fixtures. Database-using tests run against a real PostgreSQL server that must be named explicitly in
TEST_DATABASE_ADMIN_URL and be one of the approved isolated servers (tests/db_target.py); there is no fallback to
DATABASE_URL, .env or the app's database. Tests that need no database run without it.

Model calls go to a scripted in-process provider (`ScriptedProvider`), which exercises the real gateway,
budget, cache and OCR code. Live SoCLaaS tests are marked `live` and skipped by default.
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.container import Container, build_container
from app.main import create_app
from app.models import Base
from app.providers.base import ChatRequest, ChatResult, ProviderError, Usage
from app.providers.catalog import ModelCatalog
from tests import db_target

API_DIR = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
# USD→SGD rate of the captured live runs (docs/math-agent/math-teacher-fresh-chain-context-off-on-report.md). Tests that
# price calls with the tracked USD replay catalogue use it explicitly instead of whatever a machine's .env holds.
REPLAY_FX_USD_TO_SGD = Decimal("1.35")


def make_catalog(price_in: str = "1.00", price_out: str = "4.00", currency: str = "SGD") -> ModelCatalog:
    pricing = {"currency": currency, "input_per_mtok": price_in, "output_per_mtok": price_out}
    return ModelCatalog.model_validate({
        "models": [
            {"id": "vision-test", "vision": True, "structured_output": "json_schema", "max_output_tokens": 6000,
             "context_window": 32768, "pricing": pricing},
            {"id": "fast-test", "vision": False, "structured_output": "json_object", "max_output_tokens": 4000,
             "context_window": 65536, "pricing": pricing},
            {"id": "reason-test", "vision": False, "structured_output": "none", "max_output_tokens": 8000,
             "context_window": 65536, "pricing": pricing, "thinking_control": "chat_template_kwargs",
             "thinking_max_output_tokens": 12000, "thinking_timeout_seconds": 300},
        ],
        "routing": {"ocr": "vision-test", "fast": "fast-test", "reasoning": "reason-test"},
    })


CRITIQUE_OK = json.dumps({"verdict": "correct", "issues": [], "confidence": 0.9})
HINTS_REPLY = json.dumps({"hints": [
    {"level": "concept", "text_vi": "Em hãy nhớ lại cách phân tích tam thức bậc hai thành nhân tử."},
    {"level": "observation", "text_vi": "Em hãy xác định các hệ số và tìm cách nhóm các hạng tử."},
    {"level": "strategy", "text_vi": "Em hãy áp dụng tính chất tích bằng không sau khi phân tích thành nhân tử."},
]}, ensure_ascii=False)


def solve_requests(provider: ScriptedProvider) -> list[ChatRequest]:
    """Model requests other than hint generation, the examiner's check and the copy edit."""
    return [r for r in provider.requests if r.schema_name not in ("hints", "critique", "edited_solution")]


def echo_edit(request: ChatRequest) -> ChatResult:
    """The copy editor's reply that changes nothing: no step deleted or trimmed."""
    content = str(request.messages[-1].content)
    start = content.index("{", content.index("(các bước được đánh số):"))
    payload = json.JSONDecoder().raw_decode(content[start:])[0]
    reply = {"approach_remove": [], "parts": [{"label": p["label"], "decisions": []} for p in payload["parts"]]}
    return ChatResult(content=json.dumps(reply, ensure_ascii=False), model=request.model,
                      usage=Usage(prompt_tokens=500, completion_tokens=40), finish_reason="stop", latency_ms=5)


class ScriptedProvider:
    """In-process provider returning scripted replies (or raising scripted errors)."""

    name = "soclaas"

    def __init__(self) -> None:
        self.replies: list[Callable[[ChatRequest], ChatResult] | ProviderError | str] = []
        self.default: Callable[[ChatRequest], ChatResult] | None = None
        self.requests: list[ChatRequest] = []
        self.delay = 0.0
        # Hint calls (schema "hints") get this reply without consuming the scripted queue; None = use the queue.
        self.hints_reply: str | None = HINTS_REPLY
        # The examiner (schema "critique") passes every solution unless a test sets this to None and scripts it.
        self.critique_reply: str | None = CRITIQUE_OK
        # The copy editor (schema "edited_solution") returns the solution unchanged unless a test scripts it.
        self.edit_reply: Callable[[ChatRequest], ChatResult] | None = echo_edit

    def push(self, reply: Callable[[ChatRequest], ChatResult] | ProviderError | str) -> None:
        self.replies.append(reply)

    async def chat(self, request: ChatRequest) -> ChatResult:
        self.requests.append(request)
        if self.delay:
            await asyncio.sleep(self.delay)
        if request.schema_name == "critique" and self.critique_reply is not None:
            return ChatResult(content=self.critique_reply, model=request.model,
                              usage=Usage(prompt_tokens=400, completion_tokens=60), finish_reason="stop", latency_ms=5)
        if request.schema_name == "edited_solution" and self.edit_reply is not None:
            return self.edit_reply(request)
        if request.schema_name == "hints" and self.hints_reply is not None:
            return ChatResult(content=self.hints_reply, model=request.model,
                              usage=Usage(prompt_tokens=300, completion_tokens=120), finish_reason="stop", latency_ms=5)
        reply = self.replies.pop(0) if self.replies else self.default
        if reply is None:
            raise ProviderError("server_error", "no scripted reply")
        if isinstance(reply, ProviderError):
            raise reply
        if isinstance(reply, str):
            return ChatResult(content=reply, model=request.model, usage=Usage(prompt_tokens=200, completion_tokens=50),
                              finish_reason="stop", latency_ms=5)
        return reply(request)

    async def aclose(self) -> None:
        return None


def ocr_reply(page: dict[str, Any], prompt_tokens: int = 2000, completion_tokens: int = 800
              ) -> Callable[[ChatRequest], ChatResult]:
    def make(request: ChatRequest) -> ChatResult:
        return ChatResult(content=json.dumps(page, ensure_ascii=False), model=request.model,
                          usage=Usage(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
                          finish_reason="stop", latency_ms=12)
    return make


def create_test_database(target: db_target.DatabaseTarget) -> None:
    """(Re)create the test database on the approved admin server and migrate it to head."""
    async def create() -> None:
        engine = create_async_engine(target.admin_url, isolation_level="AUTOCOMMIT")
        async with engine.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{target.test_db}"'))
            await conn.execute(text(f'CREATE DATABASE "{target.test_db}"'))
        await engine.dispose()

    asyncio.run(create())
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "migrations"))
    cfg.attributes["database_url"] = target.test_url
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")


def drop_test_database(target: db_target.DatabaseTarget) -> None:
    async def drop() -> None:
        engine = create_async_engine(target.admin_url, isolation_level="AUTOCOMMIT")
        async with engine.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{target.test_db}" WITH (FORCE)'))
        await engine.dispose()

    asyncio.run(drop())


@pytest.fixture(scope="session")
def approved_database_target() -> db_target.DatabaseTarget:
    """The approved isolated server, or UnsafeTestDatabase before any engine exists (tests/db_target.py)."""
    return db_target.resolve(os.environ, os.getpid())


@pytest.fixture(scope="session")
def database_url(approved_database_target: db_target.DatabaseTarget) -> Iterator[str]:
    create_test_database(approved_database_target)
    yield approved_database_target.test_url
    drop_test_database(approved_database_target)


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(
        environment="test", database_url=database_url, storage_backend="local",
        storage_local_dir=tmp_path / "storage", admin_dev_token="test-admin-token",  # type: ignore[arg-type]
        daily_budget_sgd=Decimal("10"), restricted_budget_sgd=Decimal("9"), warning_budget_sgd=Decimal("7"),
        per_user_daily_budget_sgd=Decimal("5"), soclaas_max_retries=1, worker_poll_seconds=0.05,
        rate_limit_requests_per_minute=10_000, rate_limit_uploads_per_hour=1000,
        rate_limit_question_edits_per_minute=1000, rate_limit_guest_sessions_per_hour_per_ip=1000,
        db_pool_size=10, fx_usd_to_sgd=REPLAY_FX_USD_TO_SGD,
    )


@pytest.fixture
def tracked_runner_config(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """For the evaluation runners' `freeze`/`check_frozen` (scripts/freshcc_evaluation.py, savedjudge_evaluation.py),
    which price with the machine's own config/models.json and the FX rate from `get_settings()`: serve the tracked
    replay catalogue for that path and the replay FX rate instead, so the tests do not depend on a machine's priced
    catalogue or .env. `frozen_hashes()` still hashes the file itself, so it must exist (README: copy the example)."""
    from app.config import get_settings
    from tests.replay import REPLAY_DIR

    local = API_DIR / "config" / "models.json"
    load = ModelCatalog.load

    def redirected(cls: type[ModelCatalog], path: Path) -> ModelCatalog:
        return load(REPLAY_DIR / "catalog.json" if Path(path) == local else path)

    monkeypatch.setattr(ModelCatalog, "load", classmethod(redirected))
    monkeypatch.setenv("FX_USD_TO_SGD", str(REPLAY_FX_USD_TO_SGD))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def provider() -> ScriptedProvider:
    return ScriptedProvider()


@pytest_asyncio.fixture
async def container(settings: Settings, provider: ScriptedProvider) -> AsyncIterator[Container]:
    c = build_container(settings, provider=provider, catalog=make_catalog())
    async with c.db.engine.begin() as conn:
        tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    try:
        yield c
    finally:
        await c.aclose()


@pytest_asyncio.fixture
async def client(container: Container, settings: Settings) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings, container, start_worker=False)
    app.state.container = container
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http


async def new_user(client: httpx.AsyncClient) -> dict[str, str]:
    response = await client.post("/api/v1/auth/guest", json={})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


@pytest_asyncio.fixture
async def auth(client: httpx.AsyncClient) -> dict[str, str]:
    return await new_user(client)


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def random_id() -> str:
    return str(uuid.uuid4())


class LiveNetworkBlocked(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def _no_live_network(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """No test reaches the network: only loopback connections (the test database) are allowed, so a misrouted
    provider call fails loudly instead of being sent. Tests marked `live` (skipped by default) are exempt."""
    if request.node.get_closest_marker("live"):
        return
    import ipaddress
    import socket

    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex

    def check(address: Any) -> None:
        if isinstance(address, tuple) and address:
            host = str(address[0])
            try:
                loopback = ipaddress.ip_address(host).is_loopback
            except ValueError:
                loopback = host == "localhost"
            if not loopback:
                raise LiveNetworkBlocked(f"network access blocked in tests: {host}")

    def connect(self: socket.socket, address: Any) -> None:
        check(address)
        real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> int:
        check(address)
        return real_connect_ex(self, address)

    real_getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if host is not None:
            check((host.decode() if isinstance(host, bytes) else host, 0))
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


@pytest.fixture(autouse=True)
def _no_quick_retry_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    """The gateway's one quick retry after an instant 5xx waits 3 s in production; tests need not wait."""
    from app.providers import gateway

    monkeypatch.setattr(gateway, "QUICK_RETRY_PAUSE_SECONDS", 0.0)
