"""故障降级矩阵：三类依赖故障 + 工具选择故障，必须在图内被兜住而不是抛出去。

与 `docs/evidence/mcp-unavailable.json` 的 HTTP 级证据互补：这里是图级断言，
可以直接进 CI、不花钱、不需要起 Java。
"""
from __future__ import annotations

import asyncio

from app.config import Settings
from app.contracts.models import EvaluationOutput
from app.llm import LlmResult, LlmUnavailable
from app.orchestration.graph import OrchestrationNodes


class WorkingMcp:
    async def search_resume_chunks(self, **_kwargs):
        return {"chunks": [{"text": "负责高并发接口", "score": 4}]}

    async def search_question_bank(self, **_kwargs):
        return {"items": [{"id": "q1", "stem": "幂等设计", "points": [], "score": 4}]}


class DownMcp:
    async def search_resume_chunks(self, **_kwargs):
        raise RuntimeError("MCP unavailable")

    async def search_question_bank(self, **_kwargs):
        raise RuntimeError("MCP unavailable")


class MissingLlm:
    async def invoke(self, **_kwargs):
        raise LlmUnavailable("未配置")


class BrokenOutputLlm:
    """始终返回总分与五维不一致的输出：repair 一次后仍失败，必须降级。"""

    async def invoke(self, **_kwargs):
        payload = EvaluationOutput(
            overallScore=10,
            scores={"relevance": 80, "completeness": 80, "professionalism": 80,
                    "starStructure": 80, "logic": 80},
            delivery={"speechRateCharactersPerMinute": 0, "pauseCount": 0,
                      "totalPauseSeconds": 0, "fillerWordCount": 0},
            improvementSuggestions=["补充证据"], sampleAnswer="回答", evidence=[],
        )
        return LlmResult(payload=payload, raw=payload.model_dump_json(), latency_ms=1)


class BrokenToolSelectionLlm:
    async def invoke_tools(self, **_kwargs):
        raise LlmUnavailable("工具选择超时")

    async def invoke(self, **_kwargs):
        raise LlmUnavailable("未配置")


def _follow_request() -> dict:
    return {
        "operation": "follow_up", "threadId": "dm:follow",
        "followUp": {
            "role": "后端工程师", "jobDescription": "高并发系统",
            "rootQuestion": "如何设计幂等？",
            "turns": [{"question": "如何设计幂等？", "answer": "我会用唯一键保证不重复执行。"}],
            "round": 1, "ownerId": "owner-1", "resumeName": "resume.pdf",
        },
    }


def _evaluate_request() -> dict:
    return {
        "operation": "evaluate", "threadId": "dm:eval",
        "evaluation": {
            "role": "后端工程师", "jobDescription": "高并发系统",
            "questionId": "q1", "questionText": "如何设计幂等？",
            "transcript": "我会用唯一键保证不重复执行。",
            "sessionId": "s", "answerId": "a1", "ownerId": "owner-1",
        },
    }


def test_fault_1_mcp_down_still_returns_a_decision():
    graph = OrchestrationNodes(Settings(), MissingLlm(), DownMcp()).build()
    state = asyncio.run(graph.ainvoke({"request": _follow_request()},
                                      config={"configurable": {"thread_id": "dm:mcp"}}))
    assert state["degraded"] is True
    assert "RuntimeError" in state["degradation_reason"]
    # 降级不是「返回空」：确定性兜底仍然给出一句可用的追问。
    assert state["decision"]["followUp"]


def test_fault_2_llm_unavailable_degrades_deterministically():
    graph = OrchestrationNodes(Settings(), MissingLlm(), WorkingMcp()).build()
    state = asyncio.run(graph.ainvoke({"request": _follow_request()},
                                      config={"configurable": {"thread_id": "dm:llm"}}))
    assert state["degraded"] is True
    assert "LlmUnavailable" in state["degradation_reason"]
    assert state["decision"]["followUp"]
    # 检索本身是成功的，降级原因不应把「MCP 正常」误报成失败。
    assert state["retrieved"]["chunks"]["chunks"][0]["text"] == "负责高并发接口"


def test_fault_3_invalid_output_repairs_once_then_degrades():
    graph = OrchestrationNodes(Settings(), BrokenOutputLlm(), WorkingMcp()).build()
    state = asyncio.run(graph.ainvoke({"request": _evaluate_request()},
                                      config={"configurable": {"thread_id": "dm:invalid"}}))
    assert state["degraded"] is True
    assert "一致性校验失败" in state["degradation_reason"]
    # 降级后仍返回一个可用的评分结构，而不是空响应。
    assert state["evaluation"]["overallScore"] > 0


def test_fault_4_tool_selection_failure_falls_back_to_static_retrieval():
    graph = OrchestrationNodes(Settings(tool_selection="llm"), BrokenToolSelectionLlm(),
                               WorkingMcp()).build()
    state = asyncio.run(graph.ainvoke({"request": _follow_request()},
                                      config={"configurable": {"thread_id": "dm:tool"}}))
    assert state["degraded"] is True
    assert state["tool_plan"]["mode"] == "fallback"
    assert "回退静态规则" in state["degradation_reason"]
    # 回退后仍按静态规则检索到简历，主流程没有中断。
    assert state["retrieved"]["chunks"]["chunks"][0]["text"] == "负责高并发接口"