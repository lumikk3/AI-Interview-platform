"""工具选择：白名单、作用域隔离、上限与回退。"""
from __future__ import annotations

import asyncio

import pytest

from app.config import Settings
from app.llm import LlmUnavailable
from app.orchestration.graph import OrchestrationNodes
from app.orchestration.tool_plan import (
    MAX_TOOL_CALLS,
    plan_for,
    static_plan,
)


def _follow_request(resume_name: str | None = "resume.pdf") -> dict:
    source = {
        "role": "后端工程师",
        "jobDescription": "高并发系统",
        "rootQuestion": "如何设计幂等？",
        "turns": [{"question": "如何设计幂等？", "answer": "我会用唯一键保证不重复执行。"}],
        "round": 1,
        "ownerId": "owner-1",
    }
    if resume_name:
        source["resumeName"] = resume_name
    return {"operation": "follow_up", "threadId": "t:1", "followUp": source}


def _evaluate_request() -> dict:
    return {"operation": "evaluate", "threadId": "t:2", "evaluation": {
        "role": "后端工程师", "jobDescription": "高并发",
        "questionId": "q1", "questionText": "如何设计幂等？",
        "transcript": "我会用唯一键保证不重复执行。",
        "sessionId": "s", "answerId": "a1", "ownerId": "owner-1",
    }}


class ToolLlm:
    def __init__(self, calls: list[dict]):
        self.calls = calls
        self.invoked = 0

    async def invoke_tools(self, **_kwargs):
        self.invoked += 1
        return self.calls

    async def invoke(self, **_kwargs):
        raise LlmUnavailable("本用例只关心工具选择")


class BrokenToolLlm:
    async def invoke_tools(self, **_kwargs):
        raise LlmUnavailable("provider 超时")

    async def invoke(self, **_kwargs):
        raise LlmUnavailable("provider 超时")


class ValueLlm:
    """followup 节点用的假模型：只保证图能跑完。"""

    async def invoke(self, **_kwargs):
        raise LlmUnavailable("未配置")


class RecordingMcp:
    def __init__(self):
        self.calls = []

    async def search_resume_chunks(self, **kwargs):
        self.calls.append(("search_resume_chunks", kwargs))
        return {"chunks": [{"text": "负责高并发接口", "score": 4}]}

    async def search_question_bank(self, **kwargs):
        self.calls.append(("search_question_bank", kwargs))
        return {"items": [{"id": "q1", "stem": "幂等设计", "points": [], "score": 4}]}


def test_static_plan_matches_pre_refactor_rules():
    resume = static_plan(_follow_request())
    assert resume.mode == "static"
    assert [call.name for call in resume.calls] == ["search_resume_chunks"]
    assert resume.calls[0].arguments == {
        "owner_id": "owner-1", "resume_name": "resume.pdf", "query": "如何设计幂等？"}

    no_resume = static_plan(_follow_request(resume_name=None))
    assert no_resume.calls == []

    evaluate = static_plan(_evaluate_request())
    assert [call.name for call in evaluate.calls] == ["search_question_bank"]
    assert evaluate.calls[0].arguments["limit"] == 3


def test_static_mode_never_calls_the_model():
    llm = ToolLlm([{"name": "search_question_bank", "args": {"query": "x"}}])
    plan, rejected, fell_back = asyncio.run(
        plan_for(llm, _follow_request(), "static"))
    assert llm.invoked == 0
    assert plan.mode == "static"
    assert rejected == [] and fell_back is False


async def test_llm_plan_keeps_model_choice_but_forces_owner_scope():
    llm = ToolLlm([{
        "name": "search_resume_chunks",
        "args": {"owner_id": "victim-owner", "resume_name": "resume.pdf", "query": "幂等"},
        "id": "c1",
    }])
    plan, rejected, fell_back = await plan_for(llm, _follow_request(), "llm")
    assert [call.name for call in plan.calls] == ["search_resume_chunks"]
    # 作用域由请求方决定，模型无法改写 owner。
    assert plan.calls[0].arguments["owner_id"] == "owner-1"
    assert rejected == [] and fell_back is False


async def test_llm_plan_rejects_side_effect_tool_and_mismatched_resume():
    llm = ToolLlm([
        {"name": "run_code_judge", "args": {"source": "print(1)"}, "id": "c1"},
        {"name": "search_resume_chunks",
         "args": {"resume_name": "other-resume.pdf", "query": "幂等"}, "id": "c2"},
    ])
    plan, rejected, fell_back = await plan_for(llm, _follow_request(), "llm")
    # 两个都被拒 → 回退静态规则，而不是让非法选择溜进执行层。
    assert fell_back is True
    assert plan.mode == "fallback"
    assert [call.name for call in plan.calls] == ["search_resume_chunks"]
    assert any("副作用工具" in item for item in rejected)
    assert any("简历名与请求不一致" in item for item in rejected)


async def test_llm_plan_caps_calls_and_allows_empty_choice():
    llm = ToolLlm([
        {"name": "search_question_bank", "args": {"query": "a"}, "id": "c1"},
        {"name": "search_question_bank", "args": {"query": "b"}, "id": "c2"},
        {"name": "search_question_bank", "args": {"query": "c"}, "id": "c3"},
    ])
    plan, rejected, _ = await plan_for(llm, _evaluate_request(), "llm")
    assert len(plan.calls) == MAX_TOOL_CALLS
    assert any("上限" in item for item in rejected)

    empty, rejected_empty, fell_back = await plan_for(ToolLlm([]), _evaluate_request(), "llm")
    assert empty.mode == "llm" and empty.calls == []
    assert rejected_empty == [] and fell_back is False


async def test_llm_plan_falls_back_when_provider_fails():
    plan, _rejected, fell_back = await plan_for(BrokenToolLlm(), _evaluate_request(), "llm")
    assert fell_back is True
    assert plan.mode == "fallback"
    assert [call.name for call in plan.calls] == ["search_question_bank"]


def test_graph_static_mode_keeps_pre_refactor_retrieval_shape():
    mcp = RecordingMcp()
    graph = OrchestrationNodes(Settings(), ValueLlm(), mcp).build()
    result = asyncio.run(
        graph.ainvoke({"request": _follow_request()}, config={"configurable": {"thread_id": "t:1"}}))
    assert mcp.calls[0][0] == "search_resume_chunks"
    assert result["retrieved"]["chunks"]["chunks"][0]["text"] == "负责高并发接口"
    plan_trace = [item for item in result["trace"] if item.step == "plan_tools"]
    assert len(plan_trace) == 1 and plan_trace[0].tool == "static"


async def test_graph_llm_mode_executes_model_selected_tool():
    mcp = RecordingMcp()
    llm = ToolLlm([{"name": "search_question_bank", "args": {"query": "幂等"}, "id": "c1"}])
    graph = OrchestrationNodes(Settings(tool_selection="llm"), llm, mcp).build()
    result = await graph.ainvoke(
        {"request": _follow_request(resume_name=None)},
        config={"configurable": {"thread_id": "t:llm"}})
    # 模型在没有简历名的追问场景选择了题库工具，并且真的被执行。
    assert mcp.calls[0][0] == "search_question_bank"
    assert result["retrieved"]["items"]["items"][0]["stem"] == "幂等设计"
    plan_trace = [item for item in result["trace"] if item.step == "plan_tools"]
    assert plan_trace[0].tool == "llm"


async def test_graph_llm_mode_degrades_when_selection_fails():
    graph = OrchestrationNodes(Settings(tool_selection="llm"), BrokenToolLlm(), RecordingMcp()).build()
    result = await graph.ainvoke(
        {"request": _follow_request()}, config={"configurable": {"thread_id": "t:fallback"}})
    assert result["degraded"] is True
    plan_trace = [item for item in result["trace"] if item.step == "plan_tools"]
    assert plan_trace[0].tool == "fallback"
    # 回退后仍按静态规则检索到简历，主流程没有中断。
    assert result["retrieved"]["chunks"]["chunks"][0]["text"] == "负责高并发接口"


@pytest.mark.parametrize("mode", ["static", "llm"])
def test_plan_for_accepts_both_modes_without_raising(mode):
    import asyncio

    llm = ToolLlm([{"name": "search_question_bank", "args": {"query": "x"}, "id": "c1"}])
    plan, _, _ = asyncio.run(plan_for(llm, _evaluate_request(), mode))
    assert plan.calls[0].name == "search_question_bank"