"""带逐调用硬超时的 MCP client 适配器。"""
from __future__ import annotations

import asyncio
import json
from contextlib import AsyncExitStack
from typing import Any, Self

from mcp import ClientSession, StdioServerParameters
from mcp.client.sse import sse_client
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client

from app.config import Settings


class McpToolError(RuntimeError):
    pass


class McpTools:
    """调用 Java MCP server；业务数据从不复制到 Python。"""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None
        self.unavailable_reason: str | None = None

    @property
    def is_open(self) -> bool:
        return self._stack is not None and self._session is not None

    async def __aenter__(self) -> Self:
        self._stack = AsyncExitStack()
        try:
            await self._open()
            self.unavailable_reason = None
            return self
        except BaseException:
            await self._stack.aclose()
            self._stack = None
            self._session = None
            raise

    async def _open(self) -> None:
        transport = self.settings.mcp_transport.lower()
        if transport in {"streamable_http", "streamable-http", "http"}:
            streams = await self._stack.enter_async_context(
                streamablehttp_client(self.settings.mcp_server_url)
            )
            read, write = streams[0], streams[1]
        elif transport == "sse":
            streams = await self._stack.enter_async_context(
                sse_client(self.settings.mcp_server_url)
            )
            read, write = streams[0], streams[1]
        elif transport == "stdio":
            args = self.settings.mcp_stdio_args.split() if self.settings.mcp_stdio_args else []
            params = StdioServerParameters(command=self.settings.mcp_stdio_command, args=args)
            read, write = await self._stack.enter_async_context(stdio_client(params))
        else:
            raise McpToolError(f"不支持的 MCP transport: {transport}")
        self._session = await self._stack.enter_async_context(ClientSession(read, write))
        await self._session.initialize()

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._stack:
            try:
                await self._stack.aclose()
            finally:
                self._stack = None
                self._session = None

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._session is None:
            if self.unavailable_reason:
                raise McpToolError(f"MCP 不可用，跳过工具调用: {self.unavailable_reason}")
            raise McpToolError("MCP session 未初始化")
        try:
            result = await asyncio.wait_for(
                self._session.call_tool(name, arguments),
                timeout=self.settings.mcp_tool_timeout_seconds,
            )
        except TimeoutError as exc:
            raise McpToolError(f"MCP tool {name} 超时") from exc
        if result.isError:
            message = "".join(item.text for item in result.content if hasattr(item, "text"))
            raise McpToolError(f"MCP tool {name} 失败: {message[:300]}")
        # Java 工具统一返回 JSON object；兼容 SDK 将 structuredContent 放在单独字段的情况。
        structured = getattr(result, "structuredContent", None)
        if structured:
            if isinstance(structured, dict) and set(structured) == {"result"}:
                return structured["result"]
            return structured
        text = "".join(item.text for item in result.content if hasattr(item, "text"))
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise McpToolError(f"MCP tool {name} 返回非 JSON") from exc

    @staticmethod
    def _require_owner(owner_id: str) -> None:
        if not owner_id or not owner_id.strip():
            raise McpToolError("ownerId 不能为空")

    async def search_question_bank(self, owner_id: str, query: str, limit: int = 5) -> dict[str, Any]:
        self._require_owner(owner_id)
        return await self.call(
            "search_question_bank",
            {"ownerId": owner_id, "query": query[:300], "limit": max(1, min(limit, 5))},
        )

    async def run_code_judge(
        self, owner_id: str, session_id: str, question_id: str, language: str,
        source: str, visible_only: bool = False,
    ) -> dict[str, Any]:
        self._require_owner(owner_id)
        return await self.call(
            "run_code_judge",
            {
                "ownerId": owner_id,
                "sessionId": session_id,
                "questionId": question_id,
                "language": language,
                "source": source[:20000],
                "visibleOnly": visible_only,
            },
        )

    async def search_resume_chunks(
        self, owner_id: str, resume_name: str, query: str, limit: int = 3
    ) -> dict[str, Any]:
        self._require_owner(owner_id)
        return await self.call(
            "search_resume_chunks",
            {
                "ownerId": owner_id,
                "resumeName": resume_name,
                "query": query[:300],
                "limit": max(1, min(limit, 3)),
            },
        )
