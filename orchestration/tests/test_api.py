"""FastAPI 决策入口与 resume 端点测试。"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import get_settings
from app.llm import LlmUnavailable
from app.main import app
from app.orchestration.graph import OrchestrationNodes


class MissingLlm:
    async def invoke(self, **_kwargs):
        raise LlmUnavailable("未配置")


class EmptyMcp:
    async def search_resume_chunks(self, **_kwargs):
        raise RuntimeError("MCP unavailable")

    async def search_question_bank(self, **_kwargs):
        raise RuntimeError("MCP unavailable")


def _request(answer: str = "") -> dict:
    return {
        "operation": "follow_up",
        "threadId": "api-session:1",
        "useInterrupt": True,
        "followUp": {
            "role": "后端工程师",
            "jobDescription": "高并发系统",
            "rootQuestion": "如何设计幂等？",
            "turns": [{"question": "如何设计幂等？", "answer": answer}],
            "round": 1,
            "ownerId": "owner-1",
        },
    }


def test_interrupt_and_resume_over_http(monkeypatch):
    from app import main
    graph = OrchestrationNodes(get_settings(), MissingLlm(), EmptyMcp()).build()
    monkeypatch.setattr(main, "_compiled", graph)
    client = TestClient(app)
    first = client.post("/v1/decisions", json=_request())
    assert first.status_code == 200
    assert first.json()["interrupted"] is True
    resumed = client.post("/v1/decisions/api-session:1/resume",
                          json={"answer": "我会使用唯一键和状态机保证重复请求不会重复执行。"})
    assert resumed.status_code == 200
    body = resumed.json()
    assert body["interrupted"] is False
    assert body["followUp"]["followUp"]


def test_lifespan_starts_graph_when_mcp_initialization_times_out(monkeypatch):
    import asyncio

    from app import main

    class SlowMcp:
        def __init__(self, _settings):
            self.unavailable_reason = None
            self.is_open = False

        async def __aenter__(self):
            await asyncio.sleep(10)

    monkeypatch.setattr(main, "McpTools", SlowMcp)
    monkeypatch.setattr(main, "_compiled", None)

    async def enter_lifespan():
        context = main.lifespan(main.app)
        await context.__aenter__()
        assert main._compiled is not None
        await context.__aexit__(None, None, None)

    asyncio.run(enter_lifespan())


def test_resume_unknown_thread_returns_404(monkeypatch):
    from app import main
    graph = OrchestrationNodes(get_settings(), MissingLlm(), EmptyMcp()).build()
    monkeypatch.setattr(main, "_compiled", graph)
    client = TestClient(app)
    response = client.post("/v1/decisions/not-a-checkpoint:1/resume",
                           json={"answer": "不应创建新线程"})
    assert response.status_code == 404

def test_response_contains_validation_contract_for_java_adapter(monkeypatch):
    from app import main
    graph = OrchestrationNodes(get_settings(), MissingLlm(), EmptyMcp()).build()
    monkeypatch.setattr(main, "_compiled", graph)
    client = TestClient(app)
    body = client.post("/v1/decisions", json=_request("我会使用唯一键和状态机保证重复请求不会重复执行。")).json()
    assert body["degraded"] is True
    assert body["validation"] is None
    assert body["trace"]
    assert "我会使用唯一键" not in str(body["trace"])
