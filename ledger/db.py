"""Async SQLAlchemy engine/session setup.

DATABASE_URL drives the dialect:
postgresql+asyncpg://... in production,
sqlite+aiosqlite:///... in tests.

Both are exercised through the same ledger.models.Base metadata.
"""

from __future__ import annotations

import os
import ssl as tls
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv

load_dotenv()

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from gateway.access import hosted
from ledger import platform_models as _platform_models  # noqa: F401
from ledger.models import Base

_ROOT = Path(__file__).resolve().parent.parent

_DEFAULT_SQLITE_PATH = _ROOT / "demo" / "replayer" / "traffic.db"

DEFAULT_DATABASE_URL = f"sqlite+aiosqlite:///{_DEFAULT_SQLITE_PATH}"


def normalize_database_url(url: str | None) -> str:
    """Normalize database URLs for SQLAlchemy async drivers.

    Neon provides PostgreSQL URLs using libpq-style parameters such as:

        sslmode=require
        channel_binding=require

    asyncpg expects SSL to be supplied as `ssl`, and does not accept
    `channel_binding` as a connection keyword through SQLAlchemy.

    Therefore:
        sslmode=require       -> ssl=require
        channel_binding=...   -> removed
    """

    # No DATABASE_URL -> use local SQLite database.
    if not url:
        return DEFAULT_DATABASE_URL

    # Keep existing SQLite test/dev behavior.
    if (
        url.startswith("sqlite+aiosqlite:///")
        and not url.startswith("sqlite+aiosqlite:////")
    ):
        rel_path = url[len("sqlite+aiosqlite:///") :]
        abs_path = (_ROOT / rel_path).resolve()
        return f"sqlite+aiosqlite:///{abs_path}"

    # Convert standard PostgreSQL URLs to the asyncpg SQLAlchemy dialect.
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]

    elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    # Parse the query parameters safely instead of using string replacement.
    parts = urlsplit(url)

    query_params = parse_qsl(
        parts.query,
        keep_blank_values=True,
    )

    normalized_params: list[tuple[str, str]] = []

    for key, value in query_params:

        # libpq/PostgreSQL parameter -> asyncpg parameter.
        if key == "sslmode":
            key = "ssl"

        # Neon may provide:
        # channel_binding=require
        #
        # asyncpg.connect() does not accept this keyword.
        if key == "channel_binding":
            continue

        normalized_params.append((key, value))

    normalized_query = urlencode(normalized_params)

    return urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            parts.path,
            normalized_query,
            parts.fragment,
        )
    )


def get_database_url() -> str:
    """Return the normalized database URL."""

    database_url = os.environ.get("CONTROLPLANE_DATABASE_URL")
    if os.getenv("VERCEL_ENV") != "preview":
        database_url = database_url or os.environ.get("DATABASE_URL")

    if hosted() and (not database_url or not database_url.startswith(
        ("postgres://", "postgresql://", "postgresql+asyncpg://")
    )):
        raise RuntimeError("Hosted services require an explicit PostgreSQL database URL.")
    return normalize_database_url(database_url)


def get_engine(database_url: str | None = None) -> AsyncEngine:
    """Create the async SQLAlchemy engine."""

    norm_url = normalize_database_url(
        database_url or get_database_url()
    )

    connect_args: dict[str, object] = {}

    # Require TLS for remote PostgreSQL/Neon connections.
    #
    # Localhost connections are left alone so local development
    # continues to work without forced SSL.
    if (
        "asyncpg" in norm_url
        and urlsplit(norm_url).hostname not in {"localhost", "127.0.0.1", "::1"}
    ):
        ssl = dict(parse_qsl(urlsplit(norm_url).query)).get("ssl")
        connect_args["ssl"] = ssl if ssl in {"verify-ca", "verify-full"} else "require"

    if connect_args.get("ssl") == "verify-full" and os.getenv("VERCEL_ENV") == "preview":
        from sqlalchemy.engine import make_url

        from gateway.preview_preflight import applies

        if applies(make_url(norm_url)):
            # asyncpg's verify-full string otherwise expects ~/.postgresql/root.crt.
            connect_args["ssl"] = tls.create_default_context()

    return create_async_engine(
        norm_url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args=connect_args,
    )


def get_sessionmaker(
    engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    """Create the async SQLAlchemy session factory."""

    return async_sessionmaker(
        engine,
        expire_on_commit=False,
    )


async def init_models(engine: AsyncEngine) -> None:
    """Create tables if they don't exist.

    Used by tests and local development.
    Production deployments apply ledger/schema.sql explicitly.
    """

    async with engine.begin() as conn:
        await conn.run_sync(
            Base.metadata.create_all
        )
