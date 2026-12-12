"""Serve explicit unavailability instead of starting an unbound Preview backend."""

import os

from fastapi import FastAPI
from fastapi.responses import JSONResponse


def unbound_preview(service: str) -> FastAPI | None:
    if (
        os.getenv("VERCEL_ENV") != "preview"
        or os.getenv("CONTROLPLANE_DEMO_FIXTURE") != "1"
        or os.getenv("CONTROLPLANE_DATABASE_URL")
    ):
        return None
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    async def unavailable(path: str):
        data = {"detail": "Preview ledger not connected. Only recorded examples are available."}
        if path == "healthz":
            data.update(
                service=service,
                status="unavailable",
                deployment={"environment": "preview", "commit": os.getenv("VERCEL_GIT_COMMIT_SHA")},
            )
        return JSONResponse(data, status_code=503, headers={"Cache-Control": "no-store"})

    return app
