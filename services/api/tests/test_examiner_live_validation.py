"""The examiner-only live runner's guards (offline: nothing here reaches a provider)."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.diagnostics.spend_guard import SessionAllowanceExceeded
from scripts import examiner_live_validation
from scripts.examiner_live_validation import ExaminerOnlyGuard, preflight


def test_the_guard_allows_only_examiner_requests_up_to_the_request_limit() -> None:
    guard = ExaminerOnlyGuard(Decimal("0.50"), Decimal(0), max_requests=2)
    with pytest.raises(SessionAllowanceExceeded):
        guard.before_reserve(Decimal("0.01"), purpose="solve", model="m")  # no solver call, ever
    guard.before_reserve(Decimal("0.01"), purpose="critique", model="m")
    guard.before_reserve(Decimal("0.01"), purpose="critique", model="m")
    with pytest.raises(SessionAllowanceExceeded):
        guard.before_reserve(Decimal("0.01"), purpose="critique", model="m")  # the 3rd request is refused
    assert guard.requests == 2 and len(guard.refused) == 2


def test_pending_reservations_count_in_full_against_the_cap() -> None:
    guard = ExaminerOnlyGuard(Decimal("0.50"), Decimal("0.10"), max_requests=12)
    guard.before_reserve(Decimal("0.30"), purpose="critique", model="m")
    guard.reserved("r1", Decimal("0.30"))  # type: ignore[arg-type]  # not yet settled: counts at 0.30
    with pytest.raises(SessionAllowanceExceeded):
        guard.before_reserve(Decimal("0.11"), purpose="critique", model="m")  # 0.10 + 0.30 + 0.11 > 0.50


def test_preflight_refuses_anything_but_the_isolated_database_and_a_live_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path,
) -> None:
    monkeypatch.setattr(examiner_live_validation, "__file__", str(tmp_path / "examiner_live_validation.py"))
    key = SimpleNamespace(get_secret_value=lambda: "k")
    ok = SimpleNamespace(database_url="postgresql+asyncpg://isodev:isodev@127.0.0.1:54339/isodev",
                         storage_local_dir=str(tmp_path / "storage"), llm_provider="soclaas", soclaas_api_key=key,
                         soclaas_base_url="https://soclaas.example/v1")
    assert preflight(ok) == []
    app_db = SimpleNamespace(**{**vars(ok), "database_url": "postgresql+asyncpg://m:m@127.0.0.1:54329/mathtutor"})
    assert preflight(app_db) == ["database is not the isolated one"]
    dead = SimpleNamespace(**{**vars(ok), "soclaas_base_url": "http://127.0.0.1:9/v1", "soclaas_api_key": None})
    assert len(preflight(dead)) == 2


def test_preflight_refuses_runner_and_storage_in_main_checkout(
    monkeypatch: pytest.MonkeyPatch, tmp_path,
) -> None:
    key = SimpleNamespace(get_secret_value=lambda: "k")
    app = examiner_live_validation.APP_CHECKOUT
    monkeypatch.setattr(examiner_live_validation, "__file__", app + "/services/api/scripts/examiner_live_validation.py")
    settings = SimpleNamespace(
        database_url="postgresql+asyncpg://isodev:isodev@127.0.0.1:54339/isodev",
        storage_local_dir=app + "/services/api/var/storage", llm_provider="soclaas",
        soclaas_api_key=key, soclaas_base_url="https://soclaas.example/v1",
    )
    assert preflight(settings) == ["storage inside the app checkout", "runner is inside the app checkout"]
    settings.storage_local_dir = str(tmp_path / "storage")
    assert preflight(settings) == ["runner is inside the app checkout"]
    monkeypatch.setattr(examiner_live_validation, "__file__", str(tmp_path / "runner.py"))
    settings.storage_local_dir = app + "/services/api/var/storage"
    assert preflight(settings) == ["storage inside the app checkout"]
