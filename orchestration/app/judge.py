"""LLM-as-judge：必须与生成模型不同源，温度 0，两次取中位数。"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import Any

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.config import Settings


class JudgeUnavailable(RuntimeError):
    """未配置独立 judge，或 judge 与生成模型同源。"""


class JudgeDecision(BaseModel):
    passed: bool
    score: float = Field(ge=0, le=100)
    reason: str = Field(min_length=1, max_length=500)


@dataclass
class JudgeResult:
    passed: bool
    score: float
    reasons: list[str] = field(default_factory=list)
    model: str = ""
    calls: int = 2

    def as_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "score": round(self.score, 2),
            "reasons": self.reasons,
            "model": self.model,
            "calls": self.calls,
        }


class OpenAIJudge:
    """独立 provider；不把 judge 和生成模型放在同一个模型名下。"""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.model = settings.judge_model
        self.enabled = bool(settings.judge_base_url and settings.judge_api_key)
        self.client = None
        if self.enabled:
            self.client = ChatOpenAI(
                model=settings.judge_model,
                api_key=settings.judge_api_key,
                base_url=settings.judge_base_url,
                timeout=settings.judge_timeout_seconds,
                max_retries=0,
                temperature=0,
            )

    def _assert_different_source(self, generation_model: str) -> None:
        if not self.enabled or self.client is None:
            raise JudgeUnavailable("未配置独立 judge provider（PYTHON_JUDGE_*）")
        if self.model == generation_model:
            raise JudgeUnavailable(
                "judge 与生成模型同源，拒绝执行 real full；请配置不同模型"
            )

    async def judge(self, *, case: dict[str, Any], actual: dict[str, Any],
                    generation_model: str) -> JudgeResult:
        self._assert_different_source(generation_model)
        prompt = _judge_prompt(case, actual)
        decisions: list[JudgeDecision] = []
        for _ in range(2):
            structured = self.client.with_structured_output(JudgeDecision)
            decisions.append(await structured.ainvoke([
                ("system", "你是独立评审员。只依据题目、候选人回答和待评结果判断，不要猜测。"),
                ("human", prompt),
            ]))
        scores = [decision.score for decision in decisions]
        median_score = statistics.median(scores)
        passed = median_score >= self.settings.judge_pass_score
        return JudgeResult(
            passed=passed,
            score=median_score,
            reasons=[decision.reason for decision in decisions],
            model=self.model,
            calls=len(decisions),
        )


def _judge_prompt(case: dict[str, Any], actual: dict[str, Any]) -> str:
    item = case.get("input", {})
    return (
        f"类别：{case.get('category')}\n"
        f"题目：{item.get('rootQuestion', '')}\n"
        f"候选人回答：{item.get('answer', '')}\n"
        f"待评结果：{actual}\n"
        "请判断该结果是否符合这一类别的预期。输出 passed、score(0-100)、reason；"
        "追问类检查是否该追问且问题具体；评分类检查分数是否落在合理区间。"
    )


class MockJudge:
    """仅用于测试；报告必须标明 mock，不能计入真实通过率。"""

    model = "mock-judge"

    async def judge(self, *, case: dict[str, Any], actual: dict[str, Any],
                    generation_model: str) -> JudgeResult:
        category = case["category"]
        if category in {"too_strict", "too_lenient"}:
            score = (actual.get("evaluation") or {}).get("overallScore", 0)
            passed = 0 <= score <= 100
        else:
            follow = actual.get("followUp") or {}
            should = category == "should_followup"
            passed = bool(follow.get("followUp")) == should
        return JudgeResult(passed=passed, score=80 if passed else 20,
                           reasons=["mock judge，仅测试用"], model=self.model, calls=1)


def build_judge(settings: Settings) -> OpenAIJudge | None:
    judge = OpenAIJudge(settings)
    return judge if judge.enabled else None