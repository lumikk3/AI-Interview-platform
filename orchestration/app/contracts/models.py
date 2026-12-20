"""决策入口的请求、输出与执行轨迹 Schema。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class FollowUpTurn(BaseModel):
    question: str = Field(default="", max_length=2000)
    answer: str = Field(default="", max_length=12000)


class FollowUpContext(BaseModel):
    role: str = Field(max_length=160)
    jobDescription: str = Field(default="", max_length=10000)
    rootQuestion: str = Field(max_length=2000)
    turns: list[FollowUpTurn] = Field(default_factory=list, max_length=20)
    round: int = Field(default=0, ge=0, le=2)
    sessionId: str = Field(default="", max_length=64)
    answerId: str = Field(default="", max_length=64)
    ownerId: str = Field(default="", max_length=160)
    resumeName: str | None = Field(default=None, max_length=255)
    # 长期记忆只接收 Java 业务侧已算好的 Top3，Python 不自行计算弱项。
    weaknessTop3: list[str] = Field(default_factory=list, max_length=3)


class CiteSpan(BaseModel):
    """追问所依据的当前回答原文片段，必须逐字来自回答。"""

    quote: str = Field(default="", max_length=300)
    start: int = Field(default=0, ge=0)
    end: int = Field(default=0, ge=0)


class FollowUpDecision(BaseModel):
    shouldFollowUp: bool | None = None
    followUp: str | None = Field(default=None, max_length=60)
    reason: str | None = Field(default=None, max_length=200)
    citeSpan: CiteSpan | None = None


class EvaluationInput(BaseModel):
    role: str = Field(max_length=160)
    jobDescription: str = Field(default="", max_length=10000)
    questionId: str = Field(max_length=64)
    questionText: str = Field(max_length=2000)
    transcript: str = Field(min_length=1, max_length=12000)
    durationSeconds: int | None = Field(default=None, ge=0)
    sessionId: str = Field(default="", max_length=64)
    answerId: str = Field(default="", max_length=64)
    ownerId: str = Field(default="", max_length=160)


class DimensionScores(BaseModel):
    relevance: float = Field(ge=0, le=100)
    completeness: float = Field(ge=0, le=100)
    professionalism: float = Field(ge=0, le=100)
    starStructure: float = Field(ge=0, le=100)
    logic: float = Field(ge=0, le=100)


class DeliveryMetrics(BaseModel):
    speechRateCharactersPerMinute: float = Field(ge=0)
    pauseCount: int = Field(ge=0)
    totalPauseSeconds: float = Field(ge=0)
    fillerWordCount: int = Field(ge=0)


class Evidence(BaseModel):
    dimension: str = Field(min_length=1, max_length=32)
    quote: str = Field(default="", max_length=500)
    startSeconds: float = Field(ge=0)
    endSeconds: float = Field(ge=0)


class EvaluationOutput(BaseModel):
    overallScore: float = Field(ge=0, le=100)
    scores: DimensionScores
    delivery: DeliveryMetrics
    improvementSuggestions: list[str] = Field(min_length=1, max_length=8)
    sampleAnswer: str = Field(min_length=1, max_length=4000)
    evidence: list[Evidence] = Field(default_factory=list, max_length=8)


class OrchestratorRequest(BaseModel):
    operation: Literal["follow_up", "evaluate"]
    threadId: str = Field(min_length=3, max_length=160)
    followUp: FollowUpContext | None = None
    evaluation: EvaluationInput | None = None
    useInterrupt: bool = False


class ResumeRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=12000)


class TraceItem(BaseModel):
    step: str
    agent: str
    tool: str | None = None
    latencyMs: int = Field(ge=0)
    tokenEstimate: int = Field(ge=0)
    digest: str


class OrchestratorResponse(BaseModel):
    operation: Literal["follow_up", "evaluate"]
    interrupted: bool = False
    threadId: str
    followUp: FollowUpDecision | None = None
    evaluation: EvaluationOutput | None = None
    rawResponse: str | None = None
    degraded: bool = False
    degradationReason: str | None = None
    validation: dict[str, Any] | None = None
    context: dict[str, Any] | None = None
    trace: list[TraceItem] = Field(default_factory=list)
