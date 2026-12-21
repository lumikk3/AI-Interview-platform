"""长上下文行为：预算裁剪与 repair 必须在真实请求路径上被触发一次。

此前这两层只有单元测试，消融里触发率是 0——这套用例专门把「写了但没跑过」的分支压出来。
"""
from __future__ import annotations

import asyncio

from app.config import Settings
from app.contracts.models import FollowUpDecision
from app.llm import LlmResult, LlmUnavailable
from app.orchestration.graph import OrchestrationNodes


class MissingLlm:
    async def invoke(self, **_kwargs):
        raise LlmUnavailable("未配置")


class BrokenMcp:
    async def search_resume_chunks(self, **_kwargs):
        raise RuntimeError("MCP unavailable")

    async def search_question_bank(self, **_kwargs):
        raise RuntimeError("MCP unavailable")


class RepairThenValidLlm:
    """第一次返回不一致输出，第二次返回合法输出，用来验证 repair 恰好触发一次。"""

    def __init__(self):
        self.calls = 0

    async def invoke(self, **_kwargs):
        self.calls += 1
        payload = (FollowUpDecision(shouldFollowUp=True, followUp=None, reason="矛盾输出")
                   if self.calls == 1 else
                   FollowUpDecision(shouldFollowUp=True, followUp="请补充量化结果与验证过程",
                                    reason="缺少结果证据",
                                    citeSpan={"quote": "优化", "start": 0, "end": 2}))
        return LlmResult(payload=payload, raw=payload.model_dump_json(), latency_ms=1)


def _evaluate_request(transcript: str) -> dict:
    return {
        "operation": "evaluate", "threadId": "ctx:eval",
        "evaluation": {
            "role": "后端工程师", "jobDescription": "高并发系统",
            "questionId": "q1", "questionText": "如何设计幂等？",
            "transcript": transcript, "sessionId": "s", "answerId": "a1",
            "ownerId": "owner-1",
        },
    }


def _follow_request(turns: list[dict]) -> dict:
    return {
        "operation": "follow_up", "threadId": "ctx:follow",
        "followUp": {
            "role": "后端工程师", "jobDescription": "高并发系统",
            "rootQuestion": "如何设计幂等？", "turns": turns, "round": 2,
            "ownerId": "owner-1",
        },
    }


def test_long_answer_is_clipped_and_stays_within_budget():
    transcript = "我负责支付网关重构，" + "按交易维度拆分库表并做幂等补偿，" * 400
    graph = OrchestrationNodes(Settings(), MissingLlm(), BrokenMcp()).build()
    state = asyncio.run(graph.ainvoke({"request": _evaluate_request(transcript)},
                                      config={"configurable": {"thread_id": "ctx:long-answer"}}))
    report = state["context_report"]
    assert report["withinBudget"] is True
    assert "answer" in report["degradedFields"]
    assert len(state["context"]["answer"]) < len(transcript)
    assert report["tokens"]["answer"] <= 610


def test_long_history_is_compressed_then_clipped():
    turns = [{"question": f"第 {i} 轮：讲讲你对幂等的理解？",
              "answer": "我做过幂等改造，先加唯一键再做状态机，" + "细节说明" * 200}
             for i in range(1, 10)]
    graph = OrchestrationNodes(Settings(), MissingLlm(), BrokenMcp()).build()
    state = asyncio.run(graph.ainvoke({"request": _follow_request(turns)},
                                      config={"configurable": {"thread_id": "ctx:long-history"}}))
    report = state["context_report"]
    assert report["withinBudget"] is True
    assert "history" in report["degradedFields"]
    # 历史被「每 3 轮压缩 + 定额裁剪」两层处理过，长度显著小于原始 9 轮原文。
    assert report["tokens"]["history"] <= 1210
    assert len(state["context"]["history"]) < sum(len(turn["answer"]) for turn in turns)


def test_repair_fires_exactly_once_on_inconsistent_followup_output():
    llm = RepairThenValidLlm()
    graph = OrchestrationNodes(Settings(), llm, BrokenMcp()).build()
    request = _follow_request([{"question": "如何设计幂等？", "answer": "我做幂等优化。"}])
    state = asyncio.run(graph.ainvoke({"request": request},
                                      config={"configurable": {"thread_id": "ctx:repair"}}))
    assert llm.calls == 2
    assert state["validation_report"]["repaired"] is True
    assert state["decision"]["followUp"] == "请补充量化结果与验证过程"