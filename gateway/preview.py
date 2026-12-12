"""Serve explicit unavailability instead of starting an unbound Preview backend."""

import os
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from ledger.db import normalize_database_url


def unbound_preview(service: str) -> FastAPI | None:
    if os.getenv("VERCEL_ENV") != "preview":
        return None
    # Both services start before endpoint exception handlers run. Validate
    # the explicit Preview binding here, without ever falling back to DATABASE_URL.
    try:
        raw = os.getenv("CONTROLPLANE_DATABASE_URL", "")
        parts = urlsplit(raw)
        if parts.scheme in {"postgres", "postgresql", "postgresql+asyncpg"}:
            url = make_url(normalize_database_url(raw))
            if url.host and url.database and (url.port is None or 0 < url.port <= 65535):
                return None
    except (ValueError, ArgumentError):
        pass
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    async def unavailable(path: str):
        data = {
            "code": "preview_database_unconfigured",
            "detail": "The Preview database connection has not been configured.",
        }
        if path == "healthz":
            data.update(
                service=service,
                status="unavailable",
                deployment={"environment": "preview", "commit": os.getenv("VERCEL_GIT_COMMIT_SHA")},
            )
        return JSONResponse(data, status_code=503, headers={"Cache-Control": "no-store"})

    return app
