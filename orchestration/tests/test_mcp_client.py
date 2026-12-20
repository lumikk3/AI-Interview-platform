"""MCP client 参数、超时和失败降级测试。"""
from __future__ import annotations

import asyncio

import pytest

from app.config import Settings
from app.mcp.client import McpToolError, McpTools


class SlowSession:
    async def call_tool(self, name, arguments):
        await asyncio.sleep(0.2)


async def test_tool_timeout_is_hard_failure():
    client = McpTools(Settings(mcp_tool_timeout_seconds=0.01))
    client._session = SlowSession()
    with pytest.raises(McpToolError, match="超时"):
        await client.call("search_question_bank", {"ownerId": "o", "query": "q", "limit": 5})


async def test_client_rejects_missing_session():
    client = McpTools(Settings())
    with pytest.raises(McpToolError, match="未初始化"):
        await client.call("search_question_bank", {})


async def test_every_tool_rejects_empty_owner_before_network():
    client = McpTools(Settings())
    with pytest.raises(McpToolError, match="ownerId"):
        await client.search_question_bank("", "query")
    with pytest.raises(McpToolError, match="ownerId"):
        await client.run_code_judge("", "s", "q", "java", "code")
    with pytest.raises(McpToolError, match="ownerId"):
        await client.search_resume_chunks("", "resume.pdf", "query")


async def test_unavailable_client_fails_fast_without_network():
    client = McpTools(Settings())
    client.unavailable_reason = "ConnectionRefused"
    with pytest.raises(McpToolError, match="MCP 不可用"):
        await client.search_question_bank("owner", "query")


async def test_broken_exit_still_releases_session_state():
    client = McpTools(Settings())

    class BrokenStack:
        async def aclose(self):
            raise RuntimeError("close failed")

    client._stack = BrokenStack()
    client._session = object()
    try:
        await client.__aexit__(None, None, None)
    except RuntimeError:
        pass
    assert client.is_open is False
    assert client._stack is None
    assert client._session is None


async def test_initialization_timeout_cleans_partial_context():
    client = McpTools(Settings(mcp_tool_timeout_seconds=0.01))

    async def slow_open():
        await asyncio.sleep(0.2)

    client._open = slow_open
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(client.__aenter__(), timeout=0.01)
    assert client._stack is None
    assert client._session is None
    assert client.is_open is False
