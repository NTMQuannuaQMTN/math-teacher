"""The test-database guard (tests/db_target.py, conftest `approved_database_target`/`database_url`) fails closed.

Pure policy tests need no database. Child-process tests run the REAL fixture path in a fresh pytest that has the
connection spy loaded (tests/db_connection_spy.py): every engine creation and socket connect is recorded and blocked,
so refusals are shown to happen before any engine or connection, and nothing can reach the app or evidence
databases even if the guard were broken. The lifecycle tests run on the approved server this session uses.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests import db_target
from tests.conftest import create_test_database, drop_test_database
from tests.db_target import ENV_VAR, UnsafeTestDatabase, resolve

API = Path(__file__).resolve().parents[1]
USER, PASSWORD = "secretuser", "pw-SECRET-1234"
APP_URL = f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:54329/mathtutor"
EVIDENCE_URL = f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:54339/isodev"
ISO_URL = f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:54349/isodev"
VERIFY_URL = f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:54359/verify"


def refusal(environ: dict[str, str]) -> str:
    with pytest.raises(UnsafeTestDatabase) as caught:
        resolve(environ, 4242)
    message = str(caught.value)
    assert PASSWORD not in message and USER not in message and "://" not in message  # no credentials or URLs
    return message


# --- policy (pure) -------------------------------------------------------------------------------------------------

def test_a_missing_variable_is_refused() -> None:
    assert "is not set" in refusal({})


def test_an_inherited_app_database_url_is_never_used() -> None:
    message = refusal({"DATABASE_URL": APP_URL})
    assert "is not set" in message and "DATABASE_URL is set but is never used" in message


@pytest.mark.parametrize("value", ["", "   ", "\t\n"])
def test_a_blank_value_is_refused(value: str) -> None:
    assert "is blank" in refusal({ENV_VAR: value})


@pytest.mark.parametrize(("url", "reason"), [
    ("not a url", "unsupported scheme"),
    (f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:port/isodev", "not a valid URL"),
    (f"postgresql://{USER}:{PASSWORD}@127.0.0.1:54349/isodev", "unsupported scheme 'postgresql'"),
    (f"mysql+aiomysql://{USER}:{PASSWORD}@127.0.0.1:54349/isodev", "unsupported scheme"),
    ("postgresql+asyncpg://127.0.0.1:54349/isodev", "has no user"),
    (f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1/isodev", "no explicit port"),
    (f"postgresql+asyncpg://{USER}:{PASSWORD}@:54349/isodev", "has no host"),
    (f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:54349/", "one plain database name"),
    (f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:54349/isodev/x", "one plain database name"),
    (f"{ISO_URL}?host=127.0.0.1&port=54329", "query strings"),
    (f"{ISO_URL}#x", "query strings"),
    (f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:54349,127.0.0.1:54329/isodev", "multi-host"),
])
def test_malformed_or_ambiguous_urls_are_refused(url: str, reason: str) -> None:
    assert reason in refusal({ENV_VAR: url})


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "LOCALHOST", "[::1]", "[::ffff:127.0.0.1]",
                                  "127.0.0.2", "db.example.com"])
@pytest.mark.parametrize(("port", "what"), [(54329, "the running app's database"),
                                            (54339, "the stale isolated evidence database")])
def test_the_app_and_evidence_ports_are_refused_on_every_host_spelling(host: str, port: int, what: str) -> None:
    message = refusal({ENV_VAR: f"postgresql+asyncpg://{USER}:{PASSWORD}@{host}:{port}/isodev"})
    assert f"port {port}" in message and what in message


@pytest.mark.parametrize("url", [
    f"postgresql+asyncpg://{USER}:{PASSWORD}@localhost:54349/isodev",      # approved port, ambiguous host spelling
    f"postgresql+asyncpg://{USER}:{PASSWORD}@[::1]:54359/verify",
    f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:54349/verify",      # approved host/port, wrong database
    f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:5432/postgres",     # a default server
    f"postgresql+asyncpg://{USER}:{PASSWORD}@127.0.0.1:54349/mathtutor",   # the app's database name
])
def test_anything_but_an_exact_approved_target_is_refused(url: str) -> None:
    assert "not an approved isolated test server" in refusal({ENV_VAR: url})


@pytest.mark.parametrize(("url", "port", "admin"), [(ISO_URL, 54349, "isodev"), (VERIFY_URL, 54359, "verify")])
def test_the_documented_isolated_targets_are_accepted(url: str, port: int, admin: str) -> None:
    target = resolve({ENV_VAR: f"  {url}  ", "DATABASE_URL": APP_URL}, 4242)
    assert (target.host, target.port, target.admin_db) == ("127.0.0.1", port, admin)
    assert target.test_db == "mathtutor_test_4242" != target.admin_db
    assert target.admin_url == url
    assert target.test_url == url.rsplit("/", 1)[0] + "/mathtutor_test_4242"  # same server and user, own database
    assert PASSWORD not in target.describe() and USER not in target.describe()
    assert set(db_target.APPROVED) == {("127.0.0.1", 54349, "isodev"), ("127.0.0.1", 54359, "verify")}


def test_generated_names_are_per_process_and_distinct_from_admin_and_app_databases() -> None:
    names = {resolve({ENV_VAR: ISO_URL}, pid).test_db for pid in (1, 2, 99999)}
    assert len(names) == 3
    assert not names & (db_target.APP_DATABASE_NAMES | {"isodev", "verify"})


# --- the real fixture path in a child pytest, with every connection recorded and blocked ---------------------------

def run_child(tmp_path: Path, environ_update: dict[str, str], node: str) -> tuple[int, str, list[dict[str, str]]]:
    log = tmp_path / "spy.jsonl"
    env = {k: v for k, v in os.environ.items() if k not in (ENV_VAR, "DATABASE_URL")}
    env.update(environ_update)
    env["DB_GUARD_SPY_LOG"] = str(log)
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                           "-p", "tests.db_connection_spy", node],
                          cwd=API, env=env, capture_output=True, text=True, timeout=180, check=False)
    lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    return proc.returncode, proc.stdout + proc.stderr, [json.loads(line) for line in lines]


DB_NODE = "tests/test_db_target_guard.py::test_this_session_uses_its_own_generated_database"


@pytest.mark.parametrize(("environ", "reason"), [
    ({}, "is not set"),
    ({"DATABASE_URL": APP_URL}, "DATABASE_URL is set but is never used"),
    ({ENV_VAR: APP_URL}, "port 54329 on a loopback address is the running app's database"),
    ({ENV_VAR: EVIDENCE_URL.replace("127.0.0.1", "localhost")}, "the stale isolated evidence database"),
])
def test_the_real_fixture_refuses_before_any_engine_or_connection(tmp_path: Path, environ: dict[str, str],
                                                                  reason: str) -> None:
    code, output, attempts = run_child(tmp_path, environ, DB_NODE)
    assert code != 0 and "UnsafeTestDatabase" in output and reason in output, output[-3000:]
    assert attempts == []  # no engine was created and no socket connect was attempted
    assert PASSWORD not in output


def test_the_spy_does_see_an_engine_for_an_approved_target(tmp_path: Path) -> None:
    """Positive control: with an approved target the fixture goes on to build an engine, which the spy records (and
    blocks, so this child never connects). Without this, an empty log above could mean a blind spy."""
    code, output, attempts = run_child(tmp_path, {ENV_VAR: VERIFY_URL}, DB_NODE)
    assert code != 0 and "UnsafeTestDatabase" not in output, output[-3000:]
    assert [a["kind"] for a in attempts] == ["create_async_engine"]


def test_tests_that_need_no_database_run_without_any_configuration(tmp_path: Path) -> None:
    code, output, attempts = run_child(tmp_path, {"DATABASE_URL": APP_URL}, "tests/test_evaluation_fixtures.py")
    assert code == 0 and "2 passed" in output, output[-3000:]
    assert attempts == []


# --- lifecycle on the approved server of this session ----------------------------------------------------------------

async def test_this_session_uses_its_own_generated_database(approved_database_target: db_target.DatabaseTarget,
                                                            database_url: str) -> None:
    target = approved_database_target
    assert database_url == target.test_url and target.test_db == f"mathtutor_test_{os.getpid()}"
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as conn:
            assert (await conn.execute(text("select current_database()"))).scalar_one() == target.test_db
            assert target.test_db != target.admin_db
    finally:
        await engine.dispose()


async def _databases(target: db_target.DatabaseTarget) -> set[str]:
    engine = create_async_engine(target.admin_url)
    try:
        async with engine.connect() as conn:
            return set((await conn.execute(text("select datname from pg_database"))).scalars())
    finally:
        await engine.dispose()


async def _has_migrations(target: db_target.DatabaseTarget) -> bool:
    engine = create_async_engine(target.test_url)
    try:
        async with engine.connect() as conn:
            return bool((await conn.execute(text("select to_regclass('alembic_version') is not null"))).scalar_one())
    finally:
        await engine.dispose()


async def test_create_and_drop_manage_only_the_generated_database(
        approved_database_target: db_target.DatabaseTarget) -> None:
    """The conftest create/drop helpers on a second target with a pid no process can have."""
    other = resolve({ENV_VAR: approved_database_target.admin_url}, 10**9 + os.getpid())
    before = await _databases(other)
    assert other.test_db not in before
    await asyncio.to_thread(create_test_database, other)
    try:
        after = await _databases(other)
        assert after == before | {other.test_db}  # exactly one database added; admin and others untouched
        assert await _has_migrations(other)
    finally:
        await asyncio.to_thread(drop_test_database, other)
    assert await _databases(other) == before
