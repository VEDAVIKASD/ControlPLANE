"""Staff ASGI surface. No gateway, platform, dotenv or customer DB imports."""

import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from . import core, lifecycle, preflight
from .api import operations_response, router


async def check():
    preflight.configuration()
    if "VERCEL_ENV" in os.environ or "VERCEL" in os.environ:
        lifecycle.transport()
        lifecycle.signer()
    db = await core.connect()
    try:
        await preflight.inspect(db)
    finally:
        await db.close()


def create_app(ui: Path):
    @asynccontextmanager
    async def lifespan(app):
        try:
            await check()
        except Exception:  # noqa: BLE001 - startup diagnostics must not leak the DSN
            raise RuntimeError("Operations startup checks failed.") from None
        app.state.ready = True
        try:
            yield
        finally:
            app.state.ready = False

    app = FastAPI(
        lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False
    )
    app.include_router(router)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Invalid request fields."}, 422)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        path = request.scope["path"]
        try:
            preflight.configuration()
            # Some serverless adapters omit lifespan. Never skip the same checks.
            if not getattr(app.state, "ready", False):
                await check()
                app.state.ready = True
        except Exception:  # noqa: BLE001
            return JSONResponse(
                {"detail": "Staff service unavailable."}, 503, headers={"Cache-Control": "no-store"}
            )
        if "https://" + request.headers.get("host", "") != preflight.ORIGIN:
            return JSONResponse(
                {"detail": "Untrusted host."}, 403, headers={"Cache-Control": "no-store"}
            )
        if path.startswith("/api/ops/"):
            response = await operations_response(request, call_next)
        else:
            response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        return response

    @app.get("/ops")
    async def page():
        return FileResponse(ui / "index.html")

    @app.get("/assets/{file}")
    async def asset(file: str):
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]+[.](js|css)", file)
            or not (ui / "assets" / file).is_file()
        ):
            return JSONResponse({}, 404)
        return FileResponse(ui / "assets" / file)

    @app.get("/api/ops-health")
    async def health():
        return {
            "status": "ready",
            "service": "cp-ops",
            "commit": os.getenv("VERCEL_GIT_COMMIT_SHA"),
        }

    return app
