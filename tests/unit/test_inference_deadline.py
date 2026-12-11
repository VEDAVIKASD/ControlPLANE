import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from gateway.routes.chat import _call_model


@pytest.mark.asyncio
@pytest.mark.parametrize("disconnected,code,status", [
    (False, "gateway_deadline", 504),
    (True, "client_disconnected", 499),
])
async def test_pending_completion_is_cancelled_once(disconnected, code, status):
    stopped = asyncio.Event()

    async def pending(payload):
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    provider = SimpleNamespace(chat_completion=AsyncMock(side_effect=pending))
    request = SimpleNamespace(is_disconnected=AsyncMock(return_value=disconnected))
    deadline = asyncio.get_running_loop().time() + (5 if disconnected else 0.05)
    response, error = await _call_model(provider, {}, "test-model", request, deadline)
    assert response is None
    assert (error.code, error.status) == (code, status)
    assert stopped.is_set()
    provider.chat_completion.assert_awaited_once_with({"model": "test-model"})
