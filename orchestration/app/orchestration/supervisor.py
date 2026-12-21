"""Supervisor：规则优先的路由器与结果汇总器。

这里刻意不做“多个 Agent 群聊”：路由只从 operation 推导，不调用模型；
传给 Worker 的是结构化 payload，不是整段聊天记录。

图是固定 DAG（没有环），因此**不设步数预算**——真正的预算是分层超时与 4200 token 上下文，
这两者是请求路径上真的会触发的约束。早前保留的 `max_steps` 与 `StepBudgetExceeded`
在生产路径不可达，已移除。
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class InterviewerPayload(BaseModel):
    role: str = ""
    jobDescription: str = ""
    rootQuestion: str = ""
    previousQuestion: str = ""
    lastAnswer: str = ""
    round: int = 0
    ownerId: str = ""
    resumeName: str | None = None
    weaknessTop3: list[str] = Field(default_factory=list, max_length=3)


class JudgePayload(BaseModel):
    role: str = ""
    jobDescription: str = ""
    questionId: str = ""
    questionText: str = ""
    transcript: str = ""
    durationSeconds: int | None = None
    ownerId: str = ""


class Handoff(BaseModel):
    task: Literal["follow_up", "evaluate"]
    agent: Literal["interviewer", "judge"]
    payload: dict[str, Any]


def route(request: dict[str, Any]) -> Handoff:
    """按任务路由；能从状态推导就不调用模型。"""
    operation = request.get("operation")
    if operation == "follow_up":
        source = request.get("followUp") or {}
        turns = source.get("turns") or []
        last = turns[-1] if turns else {}
        previous = turns[-2].get("question", "") if len(turns) >= 2 else ""
        payload = InterviewerPayload(
            role=source.get("role", ""),
            jobDescription=source.get("jobDescription", ""),
            rootQuestion=source.get("rootQuestion", ""),
            previousQuestion=previous or source.get("rootQuestion", ""),
            lastAnswer=last.get("answer", ""),
            round=source.get("round", 0),
            ownerId=source.get("ownerId", ""),
            resumeName=source.get("resumeName"),
            weaknessTop3=(source.get("weaknessTop3") or [])[:3],
        )
        return Handoff(task="follow_up", agent="interviewer", payload=payload.model_dump())
    if operation == "evaluate":
        source = request.get("evaluation") or {}
        payload = JudgePayload(
            role=source.get("role", ""),
            jobDescription=source.get("jobDescription", ""),
            questionId=source.get("questionId", ""),
            questionText=source.get("questionText", ""),
            transcript=source.get("transcript", ""),
            durationSeconds=source.get("durationSeconds"),
            ownerId=source.get("ownerId", ""),
        )
        return Handoff(task="evaluate", agent="judge", payload=payload.model_dump())
    raise ValueError(f"不支持的 operation: {operation}")


def aggregate(state: dict[str, Any]) -> dict[str, Any]:
    """只汇总结构化结果，不拼接聊天记录。"""
    handoff = state.get("handoff") or {}
    return {
        "operation": state.get("request", {}).get("operation"),
        "agent": handoff.get("agent"),
        "hasFollowUp": bool(state.get("decision")),
        "hasEvaluation": bool(state.get("evaluation")),
        "degraded": bool(state.get("degraded")),
    }