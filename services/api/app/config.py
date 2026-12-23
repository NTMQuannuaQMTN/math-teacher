"""Application settings loaded from environment variables (see `.env.example`)."""

from __future__ import annotations

import re
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "production"]
# Configuration templates mark every value an operator must supply with this prefix (infra/preview/*.template).
PLACEHOLDER = "REPLACE_ME"
_WEAK_DB_TLS = re.compile(r"[?&](?:ssl|sslmode)=(?:disable|allow|prefer|require)(?:&|$)")
_DB_PORT = re.compile(r"@[^/?#]*:(\d+)(?:/|$|\?)")
# Free preview (invite-only, ≤ SGD 50/month in total, hosting on free plans): model spending per calendar month in
# BUDGET_TIMEZONE. The default applies when MONTHLY_BUDGET_SGD is unset; a value above the ceiling is refused.
PREVIEW_MONTHLY_BUDGET_DEFAULT_SGD = Decimal("45.00")
PREVIEW_MONTHLY_BUDGET_CEILING_SGD = Decimal("50.00")
# The preview tells visitors their uploads are kept "tối đa 30 ngày" (apps/web/components/Landing.tsx).
PREVIEW_MAX_SESSION_TTL_DAYS = 30
# Free-preview solving (when the release gate opens it; app/solvers/release_gate.py). A solve costs SGD 0.06-0.16 in
# the 2026-12 live runs and at most QUESTION_BUDGET_SGD; scripts/solve_cost_model.py derives these defaults from the
# monthly budget. Solving gets its own daily allowance so it cannot use up the OCR budget.
PREVIEW_SOLVES_PER_DAY_DEFAULT = 3
PREVIEW_SOLVES_PER_DAY_CEILING = 5
PREVIEW_SOLVING_DAILY_BUDGET_DEFAULT_SGD = Decimal("1.00")
PREVIEW_SOLVING_DAILY_BUDGET_CEILING_SGD = Decimal("1.50")
PREVIEW_QUESTION_BUDGET_CEILING_SGD = Decimal("0.30")


class Settings(BaseSettings):
    # hide_input_in_errors: a refused configuration must not echo secret values into logs.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True,
                                      hide_input_in_errors=True)

    environment: Environment = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://mathtutor:mathtutor@127.0.0.1:54329/mathtutor"
    db_pool_size: int = Field(default=5, ge=1, le=50)
    # Verified TLS to the database: the server certificate must chain to this CA and match the host name
    # (equivalent to libpq sslmode=verify-full). Give a file path (e.g. a Render secret file) or the PEM text.
    database_ssl_root_cert: Path | None = None
    database_ssl_root_cert_pem: str | None = None

    # "free-preview" = Render Free web service + Supabase Free (docs: infra/preview/README.md). In production it adds
    # fail-closed checks for that hosting on top of the production checks below; it relaxes nothing.
    deployment_profile: Literal["default", "free-preview"] = "default"

    # --- Gateway / auth -------------------------------------------------------------------------
    # Shared secret sent by the Cloudflare web Worker. When set, requests without it are rejected,
    # so the API cannot be called directly around Turnstile and the gateway's checks.
    gateway_secret: SecretStr | None = None
    session_ttl_days: int = Field(default=30, ge=1, le=365)
    turnstile_secret_key: SecretStr | None = None
    turnstile_verify_url: str = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    # Cloudflare Access protects administrative routes in production.
    cf_access_team_domain: str | None = None  # e.g. "myteam.cloudflareaccess.com"
    cf_access_audience: str | None = None
    admin_emails: list[str] = Field(default_factory=list)
    # Development-only admin token. Refused in production.
    admin_dev_token: SecretStr | None = None

    # --- SoCLaaS provider -----------------------------------------------------------------------
    soclaas_base_url: str = "https://soclaas-api.comp.nus.edu.sg/v1"
    soclaas_api_key: SecretStr | None = None
    soclaas_timeout_seconds: float = Field(default=120.0, gt=0, le=600)
    soclaas_max_retries: int = Field(default=1, ge=0, le=3)
    model_catalog_path: Path = Path("config/models.json")
    # Alternative to the file: the catalogue as inline JSON (convenient for container env vars).
    model_catalog_json: str | None = None
    # Required only when a catalogue price is quoted in USD.
    fx_usd_to_sgd: Decimal | None = None
    # Explicit, test-only OCR provider. Refused in production.
    ocr_provider: Literal["soclaas", "fixture"] = "soclaas"
    # Explicit, test-only chat provider returning recorded replies per schema. Refused in production.
    llm_provider: Literal["soclaas", "fixture"] = "soclaas"

    # --- Alerts -------------------------------------------------------------------------------------
    # Optional webhook (e.g. a Slack/Discord/Google Chat incoming webhook) told when the budget state changes.
    alert_webhook_url: SecretStr | None = None

    # --- Budget ---------------------------------------------------------------------------------
    daily_budget_sgd: Decimal = Decimal("10.00")
    restricted_budget_sgd: Decimal = Decimal("9.00")
    warning_budget_sgd: Decimal = Decimal("7.00")
    per_user_daily_budget_sgd: Decimal = Decimal("1.50")
    # Ceiling for one calendar month (all users, all days). None = no monthly ceiling, except under
    # DEPLOYMENT_PROFILE=free-preview, where it defaults to PREVIEW_MONTHLY_BUDGET_DEFAULT_SGD.
    monthly_budget_sgd: Decimal | None = Field(default=None, gt=0)
    budget_timezone: str = "Asia/Singapore"
    # Longer than the longest model call (840 s streamed solve + retry overhead): a live call is never expired.
    reservation_ttl_seconds: int = Field(default=1200, ge=60)

    # --- Rate limits (per user unless stated) ---------------------------------------------------
    rate_limit_uploads_per_hour: int = 20
    rate_limit_requests_per_minute: int = 120
    rate_limit_guest_sessions_per_hour_per_ip: int = 10
    rate_limit_question_edits_per_minute: int = 60
    rate_limit_solves_per_hour: int = 30
    # New solve jobs per user per UTC day (cached answers do not count). Unset: no daily count outside the free
    # preview, PREVIEW_SOLVES_PER_DAY_DEFAULT in it.
    rate_limit_solves_per_day: int | None = Field(default=None, ge=1)

    # --- Solving (Phase 3) ----------------------------------------------------------------------
    # The free preview offers upload, OCR and review; solving (solve, hints, full solution) only when this is true AND
    # the release gate is open (app/solvers/release_gate.py: a passed held-out evaluation of this exact solving code).
    # Figures ("Vẽ hình") and tutoring are later phases: always refused in the free preview. Other profiles always
    # offer everything. See `solving_available` and `tutoring_available`.
    preview_solving_enabled: bool = False
    # Model spending on solving per budget day, all users together (reserved + spent of "solve" calls, plus
    # QUESTION_BUDGET_SGD for every queued or running solve). A new solve that would pass it is refused before it is
    # queued. Unset: no separate allowance outside the free preview, PREVIEW_SOLVING_DAILY_BUDGET_DEFAULT_SGD in it.
    solving_daily_budget_sgd: Decimal | None = Field(default=None, gt=0)
    question_budget_sgd: Decimal = Decimal("0.30")
    solve_max_revisions: int = Field(default=4, ge=0, le=6)
    # An independent examiner agent checks every solution step by step; its findings drive the revision rounds.
    solve_critic_enabled: bool = True
    # A copy editor cleans the final solution text (no change to mathematics; see app/agents/editor.py).
    solve_editor_enabled: bool = True
    # First attempt without hidden reasoning; escalate once to reasoning when the answer fails verification.
    solve_escalate_thinking: bool = True
    # Accuracy first, speed later: a solve may take up to this long. No revision is started that would likely end
    # after it. At SoCLaaS's measured ~13 output tokens/s (2026-11-07) a full plain solution alone takes ~10 minutes.
    solve_time_budget_seconds: float = Field(default=2400, ge=60, le=3600)
    # Deadline of one plain solve / revision / examiner call. Replies are streamed, so the old ~300 s cut no longer
    # applies; SoCLaaS still ends any stream at ~900 s.
    solve_call_timeout_seconds: float = Field(default=840, ge=60, le=880)
    # Geometry proofs start with hidden reasoning (now possible with streaming, up to the ~900 s stream limit); a
    # failed reasoning call falls back to plain rounds with the examiner.
    solve_geometry_thinking_first: bool = True
    # Hints come first: the full solution can be revealed after this many hints (when hints exist).
    hints_before_solution: bool = True
    min_hints_before_solution: int = Field(default=1, ge=0, le=5)
    # Tutoring (Phase 5): feedback turns per student per day (a plan limit can replace this) and per minute.
    tutoring_turns_per_day: int = Field(default=40, ge=0)
    rate_limit_tutoring_per_minute: int = 6
    # Photos/scans of notebook work, read into the work box for the student to check before sending.
    rate_limit_work_photos_per_hour: int = 20
    work_photo_max_pages: int = Field(default=3, ge=1, le=10)
    work_photo_max_chars: int = 4000

    # --- Experimental: multi-path reasoning (docs/experiments/multipath-phase1.md) -------------------------------
    # "single" is the production solver. "multi_path_verified" generates several independent candidates and, once
    # Phase 2 lands, verifies them and selects one. Phase 1 has generation only, so the mode is refused here: without
    # verification there is nothing safe to show a student. Experiments run through scripts/multipath_experiment.py.
    reasoning_mode: Literal["single", "multi_path_verified"] = "single"
    multipath_candidate_count: int = Field(default=3, ge=1, le=8)
    multipath_max_candidate_count: int = Field(default=5, ge=1, le=8)
    multipath_concurrency: int = Field(default=2, ge=1, le=5)
    multipath_max_cost_sgd: Decimal = Field(default=Decimal("0.30"), gt=0)

    # --- Uploads --------------------------------------------------------------------------------
    max_upload_bytes: int = 20 * 1024 * 1024
    max_pdf_pages: int = 20
    max_image_pixels: int = 40_000_000
    ocr_image_max_side: int = 2000
    pdf_render_scale: float = 2.0  # 144 DPI
    max_documents_per_user: int = 200

    # --- Storage --------------------------------------------------------------------------------
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_dir: Path = Path("var/storage")
    s3_endpoint_url: str | None = None  # https://<account>.r2.cloudflarestorage.com for R2
    s3_bucket: str = "math-tutor"
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    s3_region: str = "auto"
    # Supabase Storage's S3 endpoint needs path-style addressing; R2 and SeaweedFS accept either.
    s3_addressing_style: Literal["auto", "virtual", "path"] = "auto"
    # botocore's default ("when_supported") sends CRC checksums on uploads. "when_required" exists only for
    # S3-compatible stores that reject them; it is not set by any template.
    s3_request_checksum_calculation: Literal["when_supported", "when_required"] = "when_supported"

    # --- Workers --------------------------------------------------------------------------------
    run_embedded_worker: bool = True
    worker_concurrency: int = Field(default=2, ge=1, le=16)
    worker_poll_seconds: float = 1.0
    job_timeout_seconds: int = 3000  # longer than the solve's time budget (accuracy first)
    ocr_page_concurrency: int = Field(default=2, ge=1, le=8)

    @model_validator(mode="before")
    @classmethod
    def _refuse_placeholders(cls, data: Any) -> Any:
        """Refuse template placeholders before typed parsing, naming the settings but never echoing values."""
        if isinstance(data, dict):
            names = sorted(str(k).upper() for k, v in data.items() if PLACEHOLDER in _text(v))
            if names:
                raise ValueError("Configuration still contains template placeholders (" + PLACEHOLDER + "…): "
                                 + ", ".join(names))
        return data

    @model_validator(mode="after")
    def _check(self) -> Settings:
        if not (self.warning_budget_sgd < self.restricted_budget_sgd < self.daily_budget_sgd):
            raise ValueError("Budget thresholds must satisfy warning < restricted < daily ceiling")
        if self.deployment_profile == "free-preview" and self.monthly_budget_sgd is None:
            self.monthly_budget_sgd = PREVIEW_MONTHLY_BUDGET_DEFAULT_SGD
        if self.deployment_profile == "free-preview" and self.rate_limit_solves_per_day is None:
            self.rate_limit_solves_per_day = PREVIEW_SOLVES_PER_DAY_DEFAULT
        if self.deployment_profile == "free-preview" and self.solving_daily_budget_sgd is None:
            self.solving_daily_budget_sgd = PREVIEW_SOLVING_DAILY_BUDGET_DEFAULT_SGD
        if self.reasoning_mode != "single":
            raise ValueError("REASONING_MODE=multi_path_verified is not available yet: candidate verification and "
                             "selection (Phase 2) are not implemented, so it cannot answer students. Run "
                             "scripts/multipath_experiment.py for experiments.")
        if self.database_ssl_root_cert is not None and self.database_ssl_root_cert_pem is not None:
            raise ValueError("Set only one of DATABASE_SSL_ROOT_CERT and DATABASE_SSL_ROOT_CERT_PEM")
        if self.database_ssl_root_cert is not None and not self.database_ssl_root_cert.is_file():
            raise ValueError(f"DATABASE_SSL_ROOT_CERT does not exist: {self.database_ssl_root_cert}")
        if self.database_ssl_root_cert_pem is not None and "BEGIN CERTIFICATE" not in self.database_ssl_root_cert_pem:
            raise ValueError("DATABASE_SSL_ROOT_CERT_PEM is not a PEM certificate")
        if self.environment == "production":
            problems: list[str] = []
            if self.gateway_secret is None:
                problems.append("GATEWAY_SECRET is required in production")
            if self.turnstile_secret_key is None:
                problems.append("TURNSTILE_SECRET_KEY is required in production")
            if self.admin_dev_token is not None:
                problems.append("ADMIN_DEV_TOKEN must not be set in production")
            if self.ocr_provider != "soclaas":
                problems.append("OCR_PROVIDER=fixture is test-only and refused in production")
            if self.llm_provider != "soclaas":
                problems.append("LLM_PROVIDER=fixture is test-only and refused in production")
            if self.storage_backend != "s3":
                problems.append("STORAGE_BACKEND=s3 (Cloudflare R2) is required in production")
            if not (self.cf_access_team_domain and self.cf_access_audience):
                problems.append("CF_ACCESS_TEAM_DOMAIN and CF_ACCESS_AUDIENCE are required in production")
            if "sslmode=" not in self.database_url and "ssl=" not in self.database_url and \
                    not self.database_tls_verified and \
                    "@127.0.0.1" not in self.database_url and "@localhost" not in self.database_url:
                problems.append("DATABASE_URL must require TLS in production (add ?ssl=require)")
            if self.deployment_profile == "free-preview":
                problems.extend(self._free_preview_problems())
            if problems:
                raise ValueError("; ".join(problems))
        return self

    @property
    def solving_available(self) -> bool:
        """Solving, hints and full solutions: off in the free preview unless PREVIEW_SOLVING_ENABLED=true (and then
        still subject to the release gate, checked where the model catalogue is known: api.deps.require_solving and
        the worker)."""
        return self.deployment_profile != "free-preview" or self.preview_solving_enabled

    @property
    def tutoring_available(self) -> bool:
        """Figures ("Vẽ hình") and tutoring sessions: later phases, never offered in the free preview."""
        return self.deployment_profile != "free-preview"

    @property
    def database_tls_verified(self) -> bool:
        return self.database_ssl_root_cert is not None or self.database_ssl_root_cert_pem is not None

    def _free_preview_problems(self) -> list[str]:
        """Render Free + Supabase Free. Each rule keeps a guarantee that hosting would otherwise silently lose."""
        problems: list[str] = []
        if not self.database_tls_verified:
            problems.append("free-preview: set DATABASE_SSL_ROOT_CERT or DATABASE_SSL_ROOT_CERT_PEM (Supabase CA) so "
                            "the database certificate and host name are verified")
        if _WEAK_DB_TLS.search(self.database_url):
            problems.append("free-preview: remove ssl=/sslmode= values that skip verification from DATABASE_URL")
        port = _DB_PORT.search(self.database_url)
        if port and port.group(1) == "6543":
            problems.append("free-preview: DATABASE_URL uses Supabase transaction mode (6543); use the session pooler "
                            "(port 5432), which keeps prepared statements and session state")
        if "@127.0.0.1" in self.database_url or "@localhost" in self.database_url:
            problems.append("free-preview: DATABASE_URL points at a local database; set the Supabase session pooler")
        if not self.run_embedded_worker:
            problems.append("free-preview: RUN_EMBEDDED_WORKER must be true (Render Free has no background workers)")
        if not (self.s3_endpoint_url or "").startswith("https://"):
            problems.append("free-preview: S3_ENDPOINT_URL must be the https Supabase Storage S3 endpoint")
        if self.s3_addressing_style != "path":
            problems.append("free-preview: S3_ADDRESSING_STYLE=path is required by Supabase Storage")
        if self.s3_access_key_id is None or self.s3_secret_access_key is None:
            problems.append("free-preview: S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY are required")
        if self.monthly_budget_sgd is None or self.monthly_budget_sgd > PREVIEW_MONTHLY_BUDGET_CEILING_SGD:
            problems.append(f"free-preview: MONTHLY_BUDGET_SGD must be at most {PREVIEW_MONTHLY_BUDGET_CEILING_SGD} "
                            "(the preview's total monthly limit)")
        if self.rate_limit_solves_per_day is None or self.rate_limit_solves_per_day > PREVIEW_SOLVES_PER_DAY_CEILING:
            problems.append(f"free-preview: RATE_LIMIT_SOLVES_PER_DAY must be at most {PREVIEW_SOLVES_PER_DAY_CEILING}")
        if self.solving_daily_budget_sgd is None or \
                self.solving_daily_budget_sgd > PREVIEW_SOLVING_DAILY_BUDGET_CEILING_SGD:
            problems.append("free-preview: SOLVING_DAILY_BUDGET_SGD must be at most "
                            f"{PREVIEW_SOLVING_DAILY_BUDGET_CEILING_SGD}")
        if self.question_budget_sgd > PREVIEW_QUESTION_BUDGET_CEILING_SGD:
            problems.append(f"free-preview: QUESTION_BUDGET_SGD must be at most {PREVIEW_QUESTION_BUDGET_CEILING_SGD} "
                            "(the solving budget plan assumes it)")
        if self.session_ttl_days > PREVIEW_MAX_SESSION_TTL_DAYS:
            problems.append(f"free-preview: SESSION_TTL_DAYS must be at most {PREVIEW_MAX_SESSION_TTL_DAYS}: the "
                            "landing page promises uploads are kept no longer than that")
        return problems


def _text(value: object) -> str:
    if isinstance(value, SecretStr):
        return value.get_secret_value()
    if isinstance(value, (str, Path)):
        return str(value)
    if isinstance(value, list):
        return " ".join(map(str, value))
    return ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
