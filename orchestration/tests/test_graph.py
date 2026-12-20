"""LangGraph 降级与 interrupt/resume 测试。"""
from __future__ import annotations

from app.config import Settings
from app.llm import LlmUnavailable
from app.orchestration.graph import OrchestrationNodes


class MissingLlm:
    async def invoke(self, **_kwargs):
        raise LlmUnavailable("未配置")


class WorkingMcp:
    def __init__(self):
        self.calls = []

    async def search_resume_chunks(self, **kwargs):
        self.calls.append(("search_resume_chunks", kwargs))
        return {"chunks": [{"text": "负责高并发接口", "score": 4}]}

    async def search_question_bank(self, **kwargs):
        self.calls.append(("search_question_bank", kwargs))
        return {"items": [{"id": "q1", "stem": "幂等设计", "points": [], "score": 4}]}


class EmptyMcp:
    async def search_resume_chunks(self, **_kwargs):
        raise RuntimeError("MCP unavailable")

    async def search_question_bank(self, **_kwargs):
        raise RuntimeError("MCP unavailable")


def _nodes() -> OrchestrationNodes:
    return OrchestrationNodes(Settings(), MissingLlm(), EmptyMcp())


async def test_followup_degrades_without_llm_or_mcp():
    graph = _nodes().build()
    request = {
        "operation": "follow_up",
        "threadId": "s:1",
        "followUp": {
            "role": "后端工程师",
            "jobDescription": "高并发系统",
            "rootQuestion": "如何设计幂等？",
            "turns": [{"question": "如何设计幂等？", "answer": "我会使用唯一键和状态机保证重复请求不会重复执行。"}],
            "round": 1,
            "ownerId": "owner-1",
            "resumeName": "resume.pdf",
        },
    }
    result = await graph.ainvoke({"request": request}, config={"configurable": {"thread_id": "s:1"}})
    assert result["degraded"] is True
    assert result["decision"]["followUp"]


async def test_interrupt_then_resume():
    graph = _nodes().build()
    request = {
        "operation": "follow_up",
        "threadId": "s:2",
        "useInterrupt": True,
        "followUp": {
            "role": "后端工程师",
            "jobDescription": "高并发系统",
            "rootQuestion": "如何设计幂等？",
            "turns": [{"question": "如何设计幂等？", "answer": ""}],
            "round": 1,
            "ownerId": "owner-1",
        },
    }
    config = {"configurable": {"thread_id": "s:2"}}
    first = await graph.ainvoke({"request": request}, config=config)
    assert first.get("__interrupt__")
    from langgraph.types import Command
    resumed = await graph.ainvoke(Command(resume="我会使用唯一键和状态机保证重复请求不会重复执行。"), config=config)
    assert resumed["decision"]["followUp"]
    assert resumed["degraded"] is True


async def test_complete_answer_does_not_interrupt_normal_java_request():
    graph = _nodes().build()
    request = {
        "operation": "follow_up",
        "threadId": "s:complete",
        "followUp": {
            "role": "后端工程师",
            "jobDescription": "高并发系统",
            "rootQuestion": "如何设计幂等？",
            "turns": [{"question": "如何设计幂等？", "answer": "我会使用唯一键和状态机保证重复请求不会重复执行。"}],
            "round": 1,
            "ownerId": "owner-1",
        },
    }
    result = await graph.ainvoke({"request": request}, config={"configurable": {"thread_id": "s:complete"}})
    assert "__interrupt__" not in result
    assert result["decision"]
    assert all(item.step != "interrupt" for item in result["trace"])


async def test_resume_trace_does_not_repeat_completed_nodes():
    graph = _nodes().build()
    request = {
        "operation": "follow_up",
        "threadId": "s:idempotent",
        "useInterrupt": True,
        "followUp": {
            "role": "后端工程师",
            "jobDescription": "高并发系统",
            "rootQuestion": "如何设计幂等？",
            "turns": [{"question": "如何设计幂等？", "answer": ""}],
            "round": 1,
            "ownerId": "owner-1",
        },
    }
    config = {"configurable": {"thread_id": "s:idempotent"}}
    first = await graph.ainvoke({"request": request}, config=config)
    assert first.get("__interrupt__")
    from langgraph.types import Command
    resumed = await graph.ainvoke(Command(resume="我会使用唯一键和状态机保证重复请求不会重复执行。"), config=config)
    steps = [item.step for item in resumed["trace"]]
    assert steps.count("load_context") == 1
    assert steps.count("retrieve") == 1
    assert steps.count("followup") == 1
    assert steps.count("emit") == 1


async def test_retrieval_reaches_typed_prompt_and_trace_has_no_raw_text():
    mcp = WorkingMcp()
    graph = OrchestrationNodes(Settings(), MissingLlm(), mcp).build()
    request = {
        "operation": "follow_up",
        "threadId": "s:retrieval",
        "followUp": {
            "role": "后端工程师",
            "jobDescription": "高并发系统",
            "rootQuestion": "如何设计幂等？",
            "turns": [{"question": "如何设计幂等？", "answer": "我会使用唯一键和状态机保证重复请求不会重复执行。"}],
            "round": 1,
            "ownerId": "owner-1",
            "resumeName": "resume.pdf",
        },
    }
    result = await graph.ainvoke({"request": request}, config={"configurable": {"thread_id": "s:retrieval"}})
    assert mcp.calls[0][1]["owner_id"] == "owner-1"
    assert result["retrieved"]["chunks"]["chunks"][0]["text"] == "负责高并发接口"
    serialized_trace = str(result["trace"])
    assert "负责高并发接口" not in serialized_trace
    assert all(item.digest.startswith("sha256:") for item in result["trace"])

class RepairingLlm:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = 0

    async def invoke(self, **_kwargs):
        from app.llm import LlmResult
        payload = self.payloads[min(self.calls, len(self.payloads) - 1)]
        self.calls += 1
        return LlmResult(payload=payload, raw=payload.model_dump_json(), latency_ms=1)


async def test_evaluate_validation_repairs_once_and_keeps_raw_business_text_out_of_trace():
    from app.contracts.models import EvaluationOutput

    valid = EvaluationOutput(
        overallScore=80,
        scores={"relevance": 80, "completeness": 80, "professionalism": 80,
                "starStructure": 80, "logic": 80},
        delivery={"speechRateCharactersPerMinute": 0, "pauseCount": 0,
                  "totalPauseSeconds": 0, "fillerWordCount": 0},
        improvementSuggestions=["补充失败场景"],
        sampleAnswer="我使用唯一键和状态机保证幂等。",
        evidence=[{"dimension": "logic", "quote": "唯一键和状态机", "startSeconds": 0, "endSeconds": 1}],
    )
    invalid = valid.model_copy(update={"overallScore": 10, "evidence": []})
    llm = RepairingLlm([invalid, valid])
    graph = OrchestrationNodes(Settings(), llm, EmptyMcp()).build()
    request = {
        "operation": "evaluate", "threadId": "s:validate",
        "evaluation": {
            "role": "后端工程师", "jobDescription": "高并发系统",
            "questionId": "q1", "questionText": "如何设计幂等？",
            "transcript": "我使用唯一键和状态机保证幂等。",
            "sessionId": "s", "answerId": "a1", "ownerId": "owner-1",
        },
    }
    result = await graph.ainvoke({"request": request}, config={"configurable": {"thread_id": "s:validate"}})
    assert llm.calls == 2
    assert result["validation_report"]["repaired"] is True
    assert result["evaluation"]["overallScore"] == 80
    assert "唯一键和状态机" not in str(result["trace"])


async def test_invalid_model_output_after_repair_degrades_deterministically():
    from app.contracts.models import EvaluationOutput

    invalid = EvaluationOutput(
        overallScore=10,
        scores={"relevance": 80, "completeness": 80, "professionalism": 80,
                "starStructure": 80, "logic": 80},
        delivery={"speechRateCharactersPerMinute": 0, "pauseCount": 0,
                  "totalPauseSeconds": 0, "fillerWordCount": 0},
        improvementSuggestions=["补充失败场景"], sampleAnswer="回答", evidence=[],
    )
    llm = RepairingLlm([invalid, invalid])
    graph = OrchestrationNodes(Settings(), llm, EmptyMcp()).build()
    request = {
        "operation": "evaluate", "threadId": "s:validation-fallback",
        "evaluation": {
            "role": "后端工程师", "jobDescription": "高并发系统",
            "questionId": "q1", "questionText": "如何设计幂等？",
            "transcript": "我使用唯一键和状态机保证幂等。",
            "sessionId": "s", "answerId": "a1", "ownerId": "owner-1",
        },
    }
    result = await graph.ainvoke({"request": request}, config={"configurable": {"thread_id": "s:validation-fallback"}})
    assert llm.calls == 2
    assert result["degraded"] is True
    assert "一致性校验失败" in result["degradation_reason"]
    assert result["evaluation"]["overallScore"] > 0
