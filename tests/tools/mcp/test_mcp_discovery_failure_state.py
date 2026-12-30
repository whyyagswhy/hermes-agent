"""A failure already raised during discovery must survive a pass timeout.

`_discover_all` used to record per-server errors only after `asyncio.gather` returned. A
pass deadline cancels the gather before that loop runs, so a fast render failure (an
unresolved `${env:...}` in a header) was replaced by the generic discovery-timeout error of
whatever slow server kept the pass open.
"""

from __future__ import annotations

import asyncio

import pytest

from tests.tools.mcp.fixtures import reset_mcp_state
from tools.mcp import manager
from tools.mcp.models import get_runtime_store
from tools.mcp.transport import _UnresolvedMcpEnvError


@pytest.fixture(autouse=True)
def _clean_mcp():
    with reset_mcp_state():
        yield


def test_render_failure_survives_a_discovery_pass_timeout(monkeypatch):
    store = get_runtime_store()
    rendered_config = {"url": "https://example.invalid/mcp"}
    slow_config = {"url": "https://slow.invalid/mcp"}

    async def _discover(name: str, config: dict):
        if name == "rendered":
            raise _UnresolvedMcpEnvError(
                "MCP server 'rendered': ${env:MISSING_VAR} in url/headers is not set in this "
                "profile's .env or secret source",
                failure_class="missing_credentials",
            )
        await asyncio.Event().wait()

    def _run_on_loop(factory, timeout=None):
        asyncio.run(asyncio.wait_for(factory(), timeout=timeout))

    monkeypatch.setattr(manager, "_discover_and_register_server", _discover)
    monkeypatch.setattr(manager._loop, "_run_on_mcp_loop", _run_on_loop)
    monkeypatch.setattr(manager._models, "_MCP_DISCOVERY_PASS_MAX_SEC", 0.2)
    with store.lock:
        store.connecting.update(
            {manager._server_key("rendered"), manager._server_key("slow")}
        )

    with pytest.raises(TimeoutError):
        manager._run_discovery_pass({"rendered": rendered_config, "slow": slow_config})

    with store.lock:
        rendered_error = store.connect_errors.get(manager._server_key("rendered"), "")
        slow_error = store.connect_errors.get(manager._server_key("slow"), "")
    assert "MISSING_VAR" in rendered_error
    assert "timed out" not in rendered_error.lower()
    assert "timed out" in slow_error.lower()
