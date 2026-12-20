"""检索内容必须进入 4200 token 预算的回归测试。"""
from __future__ import annotations

from app.config import Settings
from app.context import estimate_tokens
from app.contracts.models import FollowUpDecision
from app.llm import LlmResult
from app.orchestration.graph import OrchestrationNodes


class CapturingLlm:
    def __init__(self) -> None:
        self.system = ""
        self.user = ""

    async def invoke(self, *, system: str, user: str, schema):
        self.system = system
        self.user = user
        return LlmResult(
            payload=FollowUpDecision(followUp=None, reason="信息足够，不追问"),
            raw="{}",
            latency_ms=1,
        )


class LargeMcp:
    async def search_resume_chunks(self, **_kwargs):
        return {"chunks": [{"text": "检" * 600, "score": 9} for _ in range(3)]}

    async def search_question_bank(self, **_kwargs):
        return {"items": [
            {"id": f"q{index}", "stem": "题" * 300,
             "points": ["点" * 60 for _ in range(3)], "score": 9}
            for index in range(5)
        ]}


def _request() -> dict:
    return {
        "operation": "follow_up",
        "threadId": "budget:1",
        "followUp": {
            "role": "后端工程师",
            "jobDescription": "负责高并发交易系统。" * 100,
            "rootQuestion": "如何设计幂等？",
            "turns": [{"question": "如何设计幂等？", "answer": "答" * 600}],
            "round": 1,
            "ownerId": "owner-1",
            "resumeName": "resume.pdf",
        },
    }


async def test_retrieval_is_counted_and_clipped_by_budget():
    llm = CapturingLlm()
    graph = OrchestrationNodes(Settings(), llm, LargeMcp()).build()
    result = await graph.ainvoke(
        {"request": _request()},
        config={"configurable": {"thread_id": "budget:1"}},
    )

    report = result["context_report"]
    assert report["withinBudget"] is True
    assert report["total"] <= 4200
    assert report["tokens"]["retrieval"] <= 800
    assert "retrieval" in report["degradedFields"]
    # 进入 Prompt 的是裁剪后的检索，不是完整 3×600 段。
    assert estimate_tokens(result["context"]["retrieval"]) <= 800
    assert estimate_tokens(result["context"]["retrieval"]) < estimate_tokens(
        '{"chunks": [{"text": "' + "检" * 1800 + '"}]}'
    )
    assert estimate_tokens(llm.system) <= 4200


async def test_evaluate_retrieval_is_also_clipped():
    llm = CapturingLlm()
    graph = OrchestrationNodes(Settings(), llm, LargeMcp()).build()
    request = {
        "operation": "evaluate",
        "threadId": "budget:evaluate",
        "evaluation": {
            "role": "后端工程师",
            "jobDescription": "负责高并发交易系统。" * 100,
            "questionId": "q1",
            "questionText": "如何设计幂等？",
            "transcript": "答" * 600,
            "ownerId": "owner-1",
        },
    }
    result = await graph.ainvoke(
        {"request": request},
        config={"configurable": {"thread_id": "budget:evaluate"}},
    )
    assert result["context_report"]["withinBudget"] is True
    assert result["context_report"]["tokens"]["retrieval"] <= 800
    assert result["context_report"]["degradedFields"] == ["retrieval"]