"""Supervisor：规则优先的路由器与结果汇总器。

这里刻意不做“多个 Agent 群聊”：路由只从 operation 推导，不调用模型；
传给 Worker 的是结构化 payload，不是整段聊天记录。
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

MAX_STEPS = 6


class StepBudgetExceeded(RuntimeError):
    """超过单轮执行预算，必须走确定性降级/返回。"""


class PlannerPayload(BaseModel):
    """生产环境的 Planner 仍在 Java；该契约用于文档与跨语言对齐。"""

    jobDescription: str = ""
    skillProfile: dict[str, Any] | None = None
    weaknessTop3: list[str] = Field(default_factory=list, max_length=3)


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
    step: int = Field(ge=1, le=MAX_STEPS)
    payload: dict[str, Any]


def build_planner_payload(
    job_description: str,
    skill_profile: dict[str, Any] | None = None,
    weakness_top3: list[str] | None = None,
) -> PlannerPayload:
    """只返回结构化 Planner 契约；不在这里调用题库或模型。"""
    return PlannerPayload(
        jobDescription=job_description or "",
        skillProfile=skill_profile,
        weaknessTop3=list(weakness_top3 or [])[:3],
    )


def route(request: dict[str, Any], step: int = 1) -> Handoff:
    """按任务路由；能从状态推导就不调用模型。"""
    if step < 1 or step > MAX_STEPS:
        raise StepBudgetExceeded(f"单轮步数 {step} 超出上限 {MAX_STEPS}")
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
        return Handoff(task="follow_up", agent="interviewer", step=step, payload=payload.model_dump())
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
        return Handoff(task="evaluate", agent="judge", step=step, payload=payload.model_dump())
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