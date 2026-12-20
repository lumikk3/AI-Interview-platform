"""Supervisor 规则路由与 typed handoff 测试。"""
from __future__ import annotations

import pytest

from app.orchestration.graph import OrchestrationNodes
from app.orchestration.supervisor import (
    MAX_STEPS,
    StepBudgetExceeded,
    aggregate,
    build_planner_payload,
    route,
)


def _follow_request() -> dict:
    return {
        "operation": "follow_up",
        "threadId": "s:1",
        "followUp": {
            "role": "后端工程师", "jobDescription": "高并发", "rootQuestion": "如何做幂等？",
            "turns": [
                {"question": "如何做幂等？", "answer": "第一轮回答"},
                {"question": "追问失败场景", "answer": "第二轮回答"},
            ],
            "round": 2, "ownerId": "owner-1", "resumeName": "resume.pdf",
            "weaknessTop3": ["系统设计", "性能优化", "表达结构", "多余弱项"],
        },
    }


def _evaluate_request() -> dict:
    return {
        "operation": "evaluate",
        "threadId": "s:eval",
        "evaluation": {
            "role": "后端工程师", "jobDescription": "高并发", "questionId": "q1",
            "questionText": "如何做幂等？", "transcript": "唯一键与状态机。",
            "durationSeconds": 60, "ownerId": "owner-1",
        },
    }


def test_follow_up_routes_to_interviewer_with_typed_payload():
    handoff = route(_follow_request())
    assert handoff.task == "follow_up"
    assert handoff.agent == "interviewer"
    assert handoff.step == 1
    assert handoff.payload["lastAnswer"] == "第二轮回答"
    assert handoff.payload["previousQuestion"] == "如何做幂等？"
    assert len(handoff.payload["weaknessTop3"]) == 3
    # 不把完整聊天记录塞进 payload；历史由图内的记忆层压缩后进入 Prompt。
    assert "turns" not in handoff.payload


def test_evaluate_routes_to_judge_without_calling_a_model():
    handoff = route(_evaluate_request())
    assert handoff.task == "evaluate"
    assert handoff.agent == "judge"
    assert handoff.payload["transcript"] == "唯一键与状态机。"
    assert handoff.payload["questionId"] == "q1"


def test_step_budget_is_real_and_exceeded_is_explicit():
    assert MAX_STEPS == 6
    assert OrchestrationNodes.max_steps == 6
    with pytest.raises(StepBudgetExceeded):
        route(_follow_request(), step=MAX_STEPS + 1)


def test_planner_payload_is_a_contract_only_and_caps_weakness():
    payload = build_planner_payload("JD", {"skills": ["Java"]}, ["a", "b", "c", "d"])
    assert payload.jobDescription == "JD"
    assert payload.weaknessTop3 == ["a", "b", "c"]


def test_aggregate_reports_only_structured_state():
    state = {
        "request": {"operation": "follow_up"},
        "handoff": {"agent": "interviewer"},
        "decision": {"followUp": None},
        "degraded": True,
    }
    summary = aggregate(state)
    assert summary == {
        "operation": "follow_up", "agent": "interviewer",
        "hasFollowUp": True, "hasEvaluation": False, "degraded": True,
    }