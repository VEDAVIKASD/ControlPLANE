"""Apply workspace authorization before querying the shared audit ledger."""
from fastapi import HTTPException

from gateway.access import tenant_scope
from gateway.platform_access import (
    KEY_PREFIX,
    MANAGERS,
    enabled,
    key_workspace,
    membership,
    require_browser_write,
    session_account,
)


async def console_scope(request, requested=None, *, write=False):
    workspace = request.headers.get("x-controlplane-workspace")
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    key = scheme.lower() == "bearer" and token.startswith(KEY_PREFIX)
    if not enabled() or (workspace is None and not key):
        return tenant_scope(request, requested, write=write)
    async with request.app.state.sessionmaker() as session:
        if key:
            route = request.scope["route"].path
            if write or route not in {"/api/events", "/api/events/{request_id}",
                                     "/api/events/{request_id}/verification", "/api/summary"}:
                raise HTTPException(403, "This route requires a browser session.")
            tenant = (await key_workspace(session, token, "audit:read")).id
            if workspace is not None and workspace != tenant:
                raise HTTPException(403, "Workspace access denied.")
        else:
            account = await session_account(session, request)
            if write:
                require_browser_write(request)
            record = await membership(session, account, workspace, MANAGERS if write else None)
            tenant = record.workspace_id
        if requested is not None and requested != tenant:
            raise HTTPException(403, "Workspace access denied.")
        return tenant
