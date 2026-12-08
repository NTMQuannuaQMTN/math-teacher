"""Manual, operator-run database migration for the free preview (Supabase Free). Never runs on container start.

Render Free has no pre-deploy command or shell, so migrations are run from the operator's machine:

    PREVIEW_DATABASE_URL='postgresql+asyncpg://postgres.<ref>:<password>@<pooler-host>:5432/postgres' \\
    PREVIEW_DATABASE_CA=/path/to/supabase-ca.crt \\
    uv run python scripts/preview_migrate.py --confirm-host <pooler-host> [--sql] [--current]

Safety rules (fail closed):
- reads only PREVIEW_DATABASE_URL / PREVIEW_DATABASE_CA, never `.env` or DATABASE_URL, so a developer's local
  settings can't redirect it;
- refuses template placeholders, transaction mode (port 6543) and any connection without a CA-verified certificate
  (host name checked), except `--local-rehearsal` against a loopback disposable database;
- `--confirm-host` must repeat the URL's host exactly;
- `--sql` prints the migration SQL without connecting; `--current` only reports the applied revision.

After every run (also when already at head) the Data API lockdown is applied and verified: Supabase grants the
`anon` / `authenticated` / `service_role` API roles default privileges on new `public` tables, and a table without
row-level security is then readable and writable with the project's public key. The app connects as the table owner,
which RLS does not restrict, so enabling RLS with no policies and revoking the API roles' grants changes nothing for
the app and closes the Data API path (docs: supabase.com/docs/guides/api/securing-your-api).
"""

from __future__ import annotations

import argparse
import asyncio
import os
import ssl
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "REPLACE_ME"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class Refused(Exception):
    pass


def plan(url: str | None, ca: str | None, confirm_host: str | None, *, local_rehearsal: bool,
         sql_only: bool) -> tuple[str, dict[str, Any]]:
    """Validate inputs; return (url, asyncpg connect args). Raises Refused with the reason."""
    if not url:
        raise Refused("PREVIEW_DATABASE_URL is not set")
    if PLACEHOLDER in url or (ca and PLACEHOLDER in ca):
        raise Refused("inputs still contain template placeholders")
    parts = urlsplit(url)
    if not parts.scheme.startswith("postgresql+asyncpg"):
        raise Refused("PREVIEW_DATABASE_URL must use the postgresql+asyncpg:// scheme")
    host = parts.hostname or ""
    if parts.port == 6543:
        raise Refused("transaction-mode pooler (6543) is not supported; use the session pooler (5432) or direct")
    if "ssl=" in parts.query or "sslmode=" in parts.query:
        raise Refused("remove ssl=/sslmode= from the URL; TLS verification comes from PREVIEW_DATABASE_CA")
    if sql_only:
        return url, {}
    if confirm_host != host:
        raise Refused(f"--confirm-host must repeat the database host exactly ({host!r})")
    if local_rehearsal:
        if host not in LOOPBACK:
            raise Refused("--local-rehearsal is only for a loopback disposable database")
        return url, {}
    if not ca:
        raise Refused("PREVIEW_DATABASE_CA (Supabase CA certificate file) is required")
    if not Path(ca).is_file():
        raise Refused(f"PREVIEW_DATABASE_CA does not exist: {ca}")
    context = ssl.create_default_context(cafile=ca)  # CERT_REQUIRED + host name check (verify-full)
    return url, {"ssl": context}


def _config(url: str, connect_args: dict[str, Any]) -> Any:
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.attributes["database_url"] = url
    cfg.attributes["connect_args"] = connect_args
    return cfg


LOCKDOWN = """
DO $$
DECLARE r record; roles text;
BEGIN
  FOR r IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', r.tablename);
  END LOOP;
  SELECT string_agg(quote_ident(rolname), ', ') INTO roles
    FROM pg_roles WHERE rolname IN ('anon', 'authenticated', 'service_role');
  IF roles IS NOT NULL THEN
    EXECUTE 'REVOKE ALL ON ALL TABLES IN SCHEMA public FROM ' || roles;
    EXECUTE 'REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM ' || roles;
    EXECUTE 'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM ' || roles;
    EXECUTE 'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM ' || roles;
  END IF;
END $$;
"""
LOCKDOWN_CHECK = """
SELECT
  (SELECT count(*) FROM pg_tables t JOIN pg_class c ON c.relname = t.tablename
     JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public'
   WHERE t.schemaname = 'public' AND NOT c.relrowsecurity) AS tables_without_rls,
  (SELECT count(*) FROM information_schema.role_table_grants
   WHERE table_schema = 'public' AND grantee IN ('anon', 'authenticated', 'service_role')) AS api_role_grants
"""


async def lockdown(url: str, connect_args: dict[str, Any]) -> tuple[int, int]:
    """Apply and verify the Data API lockdown; returns (tables without RLS, API-role grants), both 0 when safe."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(url, connect_args=connect_args)
    try:
        async with engine.begin() as conn:
            await conn.execute(text(LOCKDOWN))
        async with engine.connect() as conn:
            row = (await conn.execute(text(LOCKDOWN_CHECK))).one()
            return int(row.tables_without_rls), int(row.api_role_grants)
    finally:
        await engine.dispose()


async def current_revision(url: str, connect_args: dict[str, Any]) -> str | None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(url, connect_args=connect_args)
    try:
        async with engine.connect() as conn:
            exists = (await conn.execute(text("SELECT to_regclass('public.alembic_version')"))).scalar()
            if exists is None:
                return None
            return (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar()
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--confirm-host")
    parser.add_argument("--sql", action="store_true", help="print SQL only (no connection)")
    parser.add_argument("--current", action="store_true", help="report the applied revision and exit")
    parser.add_argument("--local-rehearsal", action="store_true", help="loopback disposable database only")
    args = parser.parse_args(argv)
    try:
        url, connect_args = plan(os.environ.get("PREVIEW_DATABASE_URL"), os.environ.get("PREVIEW_DATABASE_CA"),
                                 args.confirm_host, local_rehearsal=args.local_rehearsal, sql_only=args.sql)
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    from alembic import command
    from alembic.script import ScriptDirectory

    cfg = _config(url, connect_args)
    head = ScriptDirectory.from_config(cfg).get_current_head()
    if args.sql:
        command.upgrade(cfg, "head", sql=True)
        return 0
    before = asyncio.run(current_revision(url, connect_args))
    print(f"host={urlsplit(url).hostname} applied={before} head={head}")
    if args.current:
        return 0
    after = before
    if before != head:
        command.upgrade(cfg, "head")
        after = asyncio.run(current_revision(url, connect_args))
        print(f"migrated: {before} -> {after}")
    without_rls, grants = asyncio.run(lockdown(url, connect_args))
    print(f"data-api lockdown: tables_without_rls={without_rls} api_role_grants={grants}")
    return 0 if after == head and without_rls == 0 and grants == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
