"""单轮决策请求的 FastAPI 入口。"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from langgraph.types import Command

from app.checkpoint import RedisTTLSaver
from app.config import get_settings
from app.contracts.models import OrchestratorRequest, OrchestratorResponse, ResumeRequest, TraceItem
from app.llm import StructuredLlm
from app.mcp.client import McpTools
from app.orchestration.graph import OrchestrationNodes

settings = get_settings()
logging.basicConfig(level=settings.log_level)
logger = logging.getLogger(__name__)

_compiled: Any = None
_tool_context: McpTools | None = None
_checkpointer_client: Any = None


def _build_checkpointer() -> Any:
    """按配置选择 checkpoint 后端；Redis 不可用时降级为单轮内存，不阻塞主流程。"""
    global _checkpointer_client
    if settings.checkpointer.lower() != "redis":
        return None
    try:
        import redis

        _checkpointer_client = redis.Redis.from_url(settings.redis_url, decode_responses=False)
        _checkpointer_client.ping()
        saver = RedisTTLSaver(_checkpointer_client, settings.checkpoint_ttl_seconds)
        logger.info("checkpointer=redis ttl=%ss", settings.checkpoint_ttl_seconds)
        return saver
    except Exception as exc:  # noqa: BLE001 - Redis 不可用时必须保持服务可启动
        _checkpointer_client = None
        logger.warning("Redis checkpointer 不可用，回退 InMemorySaver: %s", type(exc).__name__)
        return None


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _compiled, _tool_context
    _tool_context = McpTools(settings)
    try:
        # MCP 不可达时必须在启动阶段快速失败；图本身仍以降级模式启动。
        await asyncio.wait_for(_tool_context.__aenter__(), timeout=1.5)
    except Exception as exc:
        _tool_context.unavailable_reason = type(exc).__name__
        logger.warning("MCP 初始化失败或超时，图以降级模式启动", exc_info=True)
    checkpointer = _build_checkpointer()
    _compiled = OrchestrationNodes(settings, StructuredLlm(settings), _tool_context).build(
        checkpointer=checkpointer
    )
    logger.info("orchestration graph ready, mcp=%s, checkpointer=%s",
                settings.mcp_transport, settings.checkpointer)
    try:
        yield
    finally:
        if _checkpointer_client is not None:
            _checkpointer_client.close()
        if _tool_context and _tool_context.is_open:
            await _tool_context.__aexit__(None, None, None)


app = FastAPI(title="AI-Interview Orchestrator", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "orchestrator"}


def _extract_response(request: OrchestratorRequest, state: dict[str, Any]) -> OrchestratorResponse:
    trace: list[TraceItem] = state.get("trace", [])
    if request.operation == "follow_up":
        return OrchestratorResponse(
            operation="follow_up",
            threadId=request.threadId,
            followUp=state.get("decision"),
            rawResponse=state.get("raw_response"),
            degraded=state.get("degraded", False),
            degradationReason=state.get("degradation_reason"),
            validation=state.get("validation_report"),
            context=state.get("context_report"),
            trace=trace,
        )
    return OrchestratorResponse(
        operation="evaluate",
        threadId=request.threadId,
        evaluation=state.get("evaluation"),
        rawResponse=state.get("raw_response"),
        degraded=state.get("degraded", False),
        degradationReason=state.get("degradation_reason"),
        validation=state.get("validation_report"),
        context=state.get("context_report"),
        trace=trace,
    )


def _interrupted_response(request: OrchestratorRequest, result: dict[str, Any]) -> OrchestratorResponse:
    trace = list(result.get("trace", []))
    trace.append(TraceItem(step="interrupt", agent="supervisor", tool=None, latencyMs=0,
                           tokenEstimate=0, digest="sha256:interrupt"))
    return OrchestratorResponse(operation=request.operation, threadId=request.threadId,
                                interrupted=True, trace=trace)


def _timeout_seconds(request: OrchestratorRequest) -> float:
    # Java 5 秒 > Python 3.5 秒 > LLM 3 秒 > tool 1.5 秒。
    return min(settings.decision_timeout_seconds, 3.5)


async def _cleanup_checkpoint(request: OrchestratorRequest, thread_id: str) -> None:
    """线程执行完成或恢复完成后清理单轮临时 checkpoint。"""
    try:
        await asyncio.to_thread(_compiled.checkpointer.delete_thread, thread_id)
    except Exception as exc:  # noqa: BLE001 - 清理失败不能影响已完成的业务响应。
        # 清理失败不影响已完成的业务响应，但保留可诊断日志。
        logger.warning("checkpoint 清理失败: threadId=%s error=%s", request.threadId, type(exc).__name__)


@app.post("/v1/decisions", response_model=OrchestratorResponse)
async def decide(request: OrchestratorRequest) -> OrchestratorResponse:
    if request.operation == "follow_up" and request.followUp is None:
        raise HTTPException(status_code=422, detail="follow_up 请求缺少 followUp")
    if request.operation == "evaluate" and request.evaluation is None:
        raise HTTPException(status_code=422, detail="evaluate 请求缺少 evaluation")
    if _compiled is None:
        raise HTTPException(status_code=503, detail="graph 尚未初始化")
    config = {"configurable": {"thread_id": request.threadId}}
    try:
        result = await asyncio.wait_for(
            _compiled.ainvoke({"request": request.model_dump()}, config=config),
            timeout=_timeout_seconds(request),
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="编排超时") from exc
    if result.get("__interrupt__"):
        return _interrupted_response(request, result)
    response = _extract_response(request, result)
    await _cleanup_checkpoint(request, request.threadId)
    return response



@app.post("/v1/decisions/{thread_id}/resume", response_model=OrchestratorResponse)
async def resume(thread_id: str, request: ResumeRequest) -> OrchestratorResponse:
    if _compiled is None:
        raise HTTPException(status_code=503, detail="graph 尚未初始化")
    config = {"configurable": {"thread_id": thread_id}}
    try:
        snapshot = await _compiled.aget_state(config)
        values = snapshot.values if snapshot else {}
        if not values.get("request"):
            raise HTTPException(status_code=404, detail="thread checkpoint 不存在或已完成")
        original = OrchestratorRequest.model_validate(values["request"])
        result = await asyncio.wait_for(
            _compiled.ainvoke(Command(resume=request.answer), config=config),
            timeout=_timeout_seconds(original),
        )
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="编排超时") from exc
    response = _extract_response(original, result)
    await _cleanup_checkpoint(original, thread_id)
    return response



