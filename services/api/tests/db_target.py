"""Fail-closed choice of the PostgreSQL server that database-using tests may create and drop databases on.

Tests that need a database create `mathtutor_test_<pid>` on an ADMIN server, run the migrations there and drop it
afterwards (`database_url` in conftest.py). That server must be named explicitly, and only these isolated targets
are accepted (host, port and admin database must all match one entry):

    127.0.0.1:54349/isodev   the isolated development copy (container math-teacher-iso2-pg, via ./isolated.sh)
    127.0.0.1:54359/verify   clean-clone verification (a task-created container math-teacher-verify-pg)

Policy (`resolve`), checked before any engine or connection exists:
- TEST_DATABASE_ADMIN_URL must be set and non-blank. There is NO fallback: never DATABASE_URL, never .env, never
  the app's server.
- It must parse as `postgresql+asyncpg://user[:password]@host:port/database`, with an explicit port and user, a
  single database name, and no query string or fragment (asyncpg reads `?host=`/`?port=` from the query, which
  could silently redirect the connection) and no multi-host list.
- Port 54329 (the running app's database) and 54339 (the stale isolated evidence database) are refused on ANY host
  spelling, with a reason naming them; every other target that is not exactly an approved entry is refused too,
  including other loopback spellings (localhost, ::1, 127.0.0.2), whose resolution is ambiguous.
- The generated test database name must differ from the admin database and from the app's database names.

Error messages name the host, port and database only, never the user, password or URL.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import SplitResult, urlsplit, urlunsplit

ENV_VAR = "TEST_DATABASE_ADMIN_URL"
SCHEME = "postgresql+asyncpg"
APPROVED: dict[tuple[str, int, str], str] = {
    ("127.0.0.1", 54349, "isodev"): "isolated development copy (math-teacher-iso2-pg, ./isolated.sh)",
    ("127.0.0.1", 54359, "verify"): "clean-clone verification (math-teacher-verify-pg)",
}
PROHIBITED_PORTS: dict[int, str] = {
    54329: "the running app's database",
    54339: "the stale isolated evidence database",
}
APP_DATABASE_NAMES = frozenset({"mathtutor", "postgres", "template0", "template1"})
TEST_DB_PREFIX = "mathtutor_test_"
_NAME = re.compile(r"[A-Za-z0-9_]+")


class UnsafeTestDatabase(RuntimeError):
    """The test database configuration is missing or not an approved isolated target; nothing was connected."""


@dataclass(frozen=True)
class DatabaseTarget:
    host: str
    port: int
    admin_db: str
    test_db: str
    admin_url: str
    test_url: str

    def describe(self) -> str:
        return f"{self.host}:{self.port} (admin database {self.admin_db!r}, test database {self.test_db!r})"


def _refuse(reason: str) -> UnsafeTestDatabase:
    approved = ", ".join(f"{h}:{p}/{d} ({what})" for (h, p, d), what in APPROVED.items())
    return UnsafeTestDatabase(
        f"Refusing to use a test database server: {reason}. Database-using tests need {ENV_VAR} set explicitly to "
        f"one of the approved isolated servers: {approved}. See README 'Tests'.")


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped.is_loopback
    return address.is_loopback


def resolve(environ: Mapping[str, str], pid: int) -> DatabaseTarget:
    """The approved admin server and this process's test database, or UnsafeTestDatabase. Pure: no I/O."""
    raw = environ.get(ENV_VAR)
    if raw is None:
        inherited = " (DATABASE_URL is set but is never used for tests)" if environ.get("DATABASE_URL") else ""
        raise _refuse(f"{ENV_VAR} is not set{inherited}")
    raw = raw.strip()
    if not raw:
        raise _refuse(f"{ENV_VAR} is blank")
    try:
        parts: SplitResult = urlsplit(raw)
    except ValueError:
        raise _refuse(f"{ENV_VAR} is not a valid URL") from None
    if parts.scheme != SCHEME:
        raise _refuse(f"unsupported scheme {parts.scheme or '(none)'!r}; expected {SCHEME!r}")
    if "," in parts.netloc:
        raise _refuse("multi-host URLs are not accepted")
    try:
        port = parts.port
        host = parts.hostname
    except ValueError:
        raise _refuse(f"{ENV_VAR} is not a valid URL") from None
    if parts.query or parts.fragment or ";" in parts.path:
        raise _refuse("query strings, parameters and fragments are not accepted (they can redirect the connection)")
    if not host:
        raise _refuse("the URL has no host")
    if port is None:
        raise _refuse(f"the URL for host {host} has no explicit port")
    if port in PROHIBITED_PORTS:
        loop = "a loopback address" if _is_loopback(host) else f"host {host}"
        raise _refuse(f"port {port} on {loop} is {PROHIBITED_PORTS[port]}")
    if not parts.username:
        raise _refuse(f"the URL for {host}:{port} has no user")
    admin_db = parts.path[1:] if parts.path.startswith("/") else ""
    if not admin_db or not _NAME.fullmatch(admin_db):
        raise _refuse(f"the URL for {host}:{port} needs exactly one plain database name")
    if (host, port, admin_db) not in APPROVED:
        raise _refuse(f"{host}:{port}/{admin_db} is not an approved isolated test server")
    test_db = f"{TEST_DB_PREFIX}{pid}"
    if test_db == admin_db or test_db in APP_DATABASE_NAMES or admin_db in APP_DATABASE_NAMES:
        raise _refuse(f"test database {test_db!r} would not be distinct from the admin and app databases")
    test_url = urlunsplit((parts.scheme, parts.netloc, f"/{test_db}", "", ""))
    return DatabaseTarget(host, port, admin_db, test_db, raw, test_url)
