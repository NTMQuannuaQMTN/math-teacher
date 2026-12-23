"""Free preview (Render Free + Supabase Free + Workers Free): configuration is fail-closed. No database or network."""

from __future__ import annotations

import datetime as dt
import importlib.util
import ssl
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from pydantic import ValidationError

from app.config import Settings
from app.db import connect_args
from app.storage.store import S3ObjectStore

ROOT = Path(__file__).resolve().parents[3]
PREVIEW = ROOT / "infra" / "preview"
_SPEC = importlib.util.spec_from_file_location(
    "preview_migrate", Path(__file__).resolve().parents[1] / "scripts" / "preview_migrate.py")
assert _SPEC is not None and _SPEC.loader is not None
preview_migrate: Any = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(preview_migrate)


def _ca_pem() -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test root")])
    now = dt.datetime.now(dt.UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now).not_valid_after(now + dt.timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.PEM).decode()


CA = _ca_pem()
GOOD: dict[str, Any] = dict(
    environment="production", deployment_profile="free-preview",
    database_url="postgresql+asyncpg://postgres.abcd:pw@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres",
    database_ssl_root_cert_pem=CA, gateway_secret="g" * 64, turnstile_secret_key="t",
    cf_access_team_domain="team.cloudflareaccess.com", cf_access_audience="aud", storage_backend="s3",
    s3_endpoint_url="https://abcd.storage.supabase.co/storage/v1/s3", s3_region="ap-southeast-1",
    s3_bucket="math-tutor-preview", s3_addressing_style="path", s3_access_key_id="k", s3_secret_access_key="s",
)


def _settings(**overrides: Any) -> Settings:
    values = {**GOOD, **overrides}
    return Settings(_env_file=None, **{k: v for k, v in values.items() if v is not None})


def _template(name: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (PREVIEW / name).read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def test_valid_preview_settings_start() -> None:
    s = _settings()
    assert s.database_tls_verified


def test_api_template_is_refused_until_every_placeholder_is_replaced() -> None:
    values = {k.lower(): v for k, v in _template("api.env.template").items()}
    with pytest.raises(ValidationError, match="placeholders") as info:
        Settings(_env_file=None, **values)  # type: ignore[arg-type]
    for name in ["DATABASE_URL", "GATEWAY_SECRET", "SOCLAAS_API_KEY", "S3_SECRET_ACCESS_KEY", "ADMIN_EMAILS"]:
        assert name in str(info.value)
    assert "pw" not in str(info.value)  # names only, never values


def test_template_keys_are_real_settings_and_match_the_blueprint() -> None:
    template = set(_template("api.env.template"))
    fields = {name.upper() for name in Settings.model_fields}
    assert template - fields - {"PORT"} == set()  # PORT is read by the container command, not by Settings
    blueprint = {env["key"] for env in yaml.safe_load((PREVIEW / "render.yaml").read_text())["services"][0]["envVars"]}
    assert blueprint == template


@pytest.mark.parametrize(("override", "needle"), [
    ({"database_ssl_root_cert_pem": None}, "DATABASE_SSL_ROOT_CERT"),
    ({"database_url": GOOD["database_url"] + "?ssl=require"}, "skip verification"),
    ({"database_url": GOOD["database_url"].replace(":5432/", ":6543/")}, "transaction mode"),
    ({"database_url": "postgresql+asyncpg://u:p@127.0.0.1:5432/x"}, "local database"),
    ({"run_embedded_worker": False}, "RUN_EMBEDDED_WORKER"),
    ({"s3_endpoint_url": "http://abcd.storage.supabase.co/storage/v1/s3"}, "S3_ENDPOINT_URL"),
    ({"s3_addressing_style": "auto"}, "S3_ADDRESSING_STYLE"),
    ({"s3_secret_access_key": None}, "S3_ACCESS_KEY_ID"),
    ({"turnstile_secret_key": None}, "TURNSTILE"),  # production rules still apply
    ({"gateway_secret": None}, "GATEWAY_SECRET"),
    ({"storage_backend": "local"}, "STORAGE_BACKEND"),
    ({"cf_access_audience": None}, "CF_ACCESS"),
    ({"llm_provider": "fixture"}, "LLM_PROVIDER"),
])
def test_each_preview_rule_fails_closed(override: dict[str, Any], needle: str) -> None:
    with pytest.raises(ValidationError, match=needle):
        _settings(**override)


def test_ca_inputs_validated() -> None:
    with pytest.raises(ValidationError, match="does not exist"):
        _settings(database_ssl_root_cert_pem=None, database_ssl_root_cert="/nonexistent/ca.crt")
    with pytest.raises(ValidationError, match="only one"):
        _settings(database_ssl_root_cert="/nonexistent/ca.crt")
    with pytest.raises(ValidationError, match="PEM"):
        _settings(database_ssl_root_cert_pem="not a cert")


def test_default_profile_is_unchanged() -> None:
    # The existing production rules (and nothing more) apply without the preview profile.
    Settings(_env_file=None, environment="production", gateway_secret="g", turnstile_secret_key="t",
             storage_backend="s3", cf_access_team_domain="t.cloudflareaccess.com", cf_access_audience="a",
             database_url="postgresql+asyncpg://u:p@db.example.com:5432/x?ssl=require")
    assert connect_args(Settings(_env_file=None)) == {}


def test_verified_tls_context_checks_certificate_and_host(tmp_path: Path) -> None:
    for s in (_settings(), _settings(database_ssl_root_cert_pem=None,
                                     database_ssl_root_cert=_write(tmp_path / "ca.crt", CA)),
              _settings(database_ssl_root_cert_pem=CA.replace("\n", "\\n"))):
        context = connect_args(s)["ssl"]
        assert isinstance(context, ssl.SSLContext)
        assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
        assert len(context.get_ca_certs()) == 1  # only the pinned CA, not the system store


def _write(path: Path, text: str) -> str:
    path.write_text(text)
    return str(path)


def test_s3_client_uses_path_style_for_supabase() -> None:
    store = S3ObjectStore(_settings())
    config: Any = store.client.meta.config
    assert config.s3 == {"addressing_style": "path"}
    assert config.request_checksum_calculation == "when_supported"  # default kept
    assert store.client.meta.endpoint_url == GOOD["s3_endpoint_url"]


def test_render_blueprint_is_free_single_instance_and_manual() -> None:
    spec = yaml.safe_load((PREVIEW / "render.yaml").read_text())
    assert set(spec) == {"services"} and len(spec["services"]) == 1  # no databases, env groups or workers
    web = spec["services"][0]
    assert (web["type"], web["runtime"], web["plan"], web["numInstances"]) == ("web", "docker", "free", 1)
    assert web["healthCheckPath"] == "/health" and web["autoDeployTrigger"] == "off"
    for forbidden in ("disk", "preDeployCommand", "scaling", "dockerCommand"):
        assert forbidden not in web
    env = {e["key"]: e for e in web["envVars"]}
    assert env["ENVIRONMENT"]["value"] == "production" and env["DEPLOYMENT_PROFILE"]["value"] == "free-preview"
    secrets = {"DATABASE_URL", "DATABASE_SSL_ROOT_CERT_PEM", "GATEWAY_SECRET", "TURNSTILE_SECRET_KEY",
               "SOCLAAS_API_KEY", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY", "MODEL_CATALOG_JSON"}
    for key in secrets:
        assert env[key] == {"key": key, "sync": False}, key


@pytest.mark.parametrize(("url", "ca", "host", "flags", "needle"), [
    (None, None, None, {}, "not set"),
    ("postgresql+asyncpg://postgres.REPLACE_ME_REF:pw@h:5432/postgres", "ca", "h", {}, "placeholders"),
    ("postgresql://u:p@h:5432/postgres", "ca", "h", {}, "asyncpg"),
    ("postgresql+asyncpg://u:p@h:6543/postgres", "ca", "h", {}, "transaction"),
    ("postgresql+asyncpg://u:p@h:5432/postgres?sslmode=require", "ca", "h", {}, "ssl"),
    ("postgresql+asyncpg://u:p@h:5432/postgres", "ca", "other", {}, "confirm-host"),
    ("postgresql+asyncpg://u:p@h:5432/postgres", None, "h", {}, "PREVIEW_DATABASE_CA"),
    ("postgresql+asyncpg://u:p@h:5432/postgres", "/nonexistent.crt", "h", {}, "does not exist"),
    ("postgresql+asyncpg://u:p@h:5432/postgres", None, "h", {"local_rehearsal": True}, "loopback"),
])
def test_preview_migrate_refuses_unsafe_inputs(url: str | None, ca: str | None, host: str | None,
                                               flags: dict[str, bool], needle: str) -> None:
    with pytest.raises(preview_migrate.Refused, match=needle):
        preview_migrate.plan(url, ca, host, local_rehearsal=flags.get("local_rehearsal", False), sql_only=False)


def test_preview_migrate_builds_verified_tls(tmp_path: Path) -> None:
    ca = _write(tmp_path / "ca.crt", CA)
    _, args = preview_migrate.plan("postgresql+asyncpg://u:p@h:5432/postgres", ca, "h", local_rehearsal=False,
                                   sql_only=False)
    assert args["ssl"].verify_mode == ssl.CERT_REQUIRED and args["ssl"].check_hostname


def test_refused_configuration_never_echoes_values() -> None:
    with pytest.raises(ValidationError) as info:
        _settings(gateway_secret="super-secret-gateway-value", turnstile_secret_key=None)
    assert "super-secret" not in str(info.value) and "input_value" not in str(info.value)
    with pytest.raises(ValidationError) as info:
        _settings(soclaas_api_key="sk-REPLACE_ME", s3_secret_access_key="real-looking-s3-secret")
    assert "real-looking" not in str(info.value) and "SOCLAAS_API_KEY" in str(info.value)


def test_preview_monthly_budget_defaults_to_45_and_is_capped_at_50() -> None:
    from decimal import Decimal

    assert _settings().monthly_budget_sgd == Decimal("45.00")
    assert _settings(monthly_budget_sgd="50").monthly_budget_sgd == Decimal("50")
    with pytest.raises(ValidationError, match="MONTHLY_BUDGET_SGD must be at most 50"):
        _settings(monthly_budget_sgd="50.01")
    assert Settings(_env_file=None).monthly_budget_sgd is None  # other profiles: no monthly ceiling by default


def test_preview_session_lifetime_matches_the_landing_promise() -> None:
    assert _settings(session_ttl_days=30).session_ttl_days == 30
    with pytest.raises(ValidationError, match="SESSION_TTL_DAYS must be at most 30"):
        _settings(session_ttl_days=31)


def test_preview_solving_limits_default_low_and_are_capped() -> None:
    from decimal import Decimal

    s = _settings()
    assert s.rate_limit_solves_per_day == 3 and s.solving_daily_budget_sgd == Decimal("1.00")
    assert s.question_budget_sgd == Decimal("0.30")
    assert _settings(rate_limit_solves_per_day=5, solving_daily_budget_sgd="1.50").rate_limit_solves_per_day == 5
    with pytest.raises(ValidationError, match="RATE_LIMIT_SOLVES_PER_DAY must be at most 5"):
        _settings(rate_limit_solves_per_day=6)
    with pytest.raises(ValidationError, match=r"SOLVING_DAILY_BUDGET_SGD must be at most 1\.50"):
        _settings(solving_daily_budget_sgd="1.51")
    with pytest.raises(ValidationError, match=r"QUESTION_BUDGET_SGD must be at most 0\.30"):
        _settings(question_budget_sgd="0.31")
    default = Settings(_env_file=None)  # other profiles: no daily solve count or solving allowance by default
    assert default.rate_limit_solves_per_day is None and default.solving_daily_budget_sgd is None


def test_preview_turns_solving_off_unless_enabled() -> None:
    assert not _settings().solving_available
    assert _settings(preview_solving_enabled=True).solving_available
    assert Settings(_env_file=None).solving_available
    assert not _settings(preview_solving_enabled=True).tutoring_available
