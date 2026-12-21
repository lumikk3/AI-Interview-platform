"""结构化 LLM 适配器；缺少凭证属于受支持的降级模式。"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import TypeVar

from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from app.config import Settings

T = TypeVar("T", bound=BaseModel)


class LlmUnavailable(RuntimeError):
    pass


@dataclass
class LlmResult:
    payload: BaseModel
    raw: str
    latency_ms: int


class StructuredLlm:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.enabled = bool(settings.llm_api_key and settings.llm_base_url)
        self.client = None
        if self.enabled:
            self.client = ChatOpenAI(
                model=settings.llm_model,
                api_key=settings.llm_api_key,
                base_url=settings.llm_base_url,
                timeout=settings.llm_timeout_seconds,
                max_retries=0,
                temperature=0,
            )

    async def invoke(self, *, system: str, user: str, schema: type[T]) -> LlmResult:
        if not self.enabled or self.client is None:
            raise LlmUnavailable("Python LLM 未配置，使用确定性降级")
        started = time.perf_counter()
        try:
            structured = self.client.with_structured_output(schema)
            payload = await structured.ainvoke(
                [("system", system), ("human", user)],
                config={"run_timeout": self.settings.llm_timeout_seconds},
            )
            if isinstance(payload, dict):
                payload = schema.model_validate(payload)
            raw = payload.model_dump_json()
        except Exception as exc:  # provider/网络/解析失败都降级，不让答题主流程阻塞
            raise LlmUnavailable(f"Python LLM 调用失败或超时: {type(exc).__name__}") from exc
        return LlmResult(
            payload=payload,
            raw=raw,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    async def invoke_tools(self, *, system: str, user: str,
                           tools: list[dict[str, object]]) -> list[dict[str, object]]:
        """让模型在给定工具白名单里做选择；返回原始 tool_calls（未做白名单/作用域校验）。"""
        if not self.enabled or self.client is None:
            raise LlmUnavailable("Python LLM 未配置，工具选择走静态规则")
        started = time.perf_counter()
        try:
            bound = self.client.bind_tools(tools)
            response = await bound.ainvoke(
                [("system", system), ("human", user)],
                config={"run_timeout": self.settings.llm_timeout_seconds},
            )
        except Exception as exc:  # provider/网络/参数错误都回退静态规则
            raise LlmUnavailable(f"工具选择调用失败或超时: {type(exc).__name__}") from exc
        calls = list(getattr(response, "tool_calls", None) or [])
        if self.settings.log_level.upper() == "DEBUG":
            # 只记录次数与耗时，不记录模型参数内容。
            print(f"tool_selection calls={len(calls)} "
                  f"latencyMs={int((time.perf_counter() - started) * 1000)}")
        return calls

    async def invoke_json(self, *, system: str, user: str) -> LlmResult:
        if not self.enabled or self.client is None:
            raise LlmUnavailable("Python LLM 未配置，使用确定性降级")
        started = time.perf_counter()
        try:
            response = await self.client.ainvoke(
                [("system", system), ("human", user)],
                config={"run_timeout": self.settings.llm_timeout_seconds},
            )
            raw = str(response.content)
            payload = json.loads(raw)
        except Exception as exc:
            raise LlmUnavailable(f"Python LLM 调用失败或超时: {type(exc).__name__}") from exc
        return LlmResult(payload=payload, raw=raw, latency_ms=int((time.perf_counter() - started) * 1000))
