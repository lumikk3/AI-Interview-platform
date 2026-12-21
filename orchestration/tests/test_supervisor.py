"""Supervisor 规则路由与 typed handoff 测试。"""
from __future__ import annotations

import inspect

from app.orchestration.graph import OrchestrationNodes
from app.orchestration.supervisor import aggregate, route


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


def test_fixed_dag_has_no_step_budget_to_claim():
    """图是固定 DAG，没有环；步数预算在生产路径不可达，已移除。

    留着会在面试里被问「它什么时候触发」而答不上来——真正的预算在超时与 4200 token 上。
    """
    assert not hasattr(OrchestrationNodes, "max_steps")
    assert "step" not in inspect.signature(route).parameters
    assert not hasattr(__import__("app.orchestration.supervisor", fromlist=["x"]), "MAX_STEPS")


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