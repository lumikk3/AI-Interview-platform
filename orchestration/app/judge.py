"""LLM-as-judge：必须与生成模型不同源，温度 0，两次取中位数。"""
from __future__ import annotations

import asyncio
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
        structured = self.client.with_structured_output(JudgeDecision)

        async def one() -> JudgeDecision:
            return await structured.ainvoke([
                ("system", "你是独立评审员。只依据题目、候选人回答、待评结果和本题通过标准判断，不要猜测。"),
                ("human", prompt),
            ])

        # 两次调用并发执行；仍然取分数中位数，类别是否通过取两次布尔多数。
        decisions = list(await asyncio.gather(one(), one()))
        scores = [decision.score for decision in decisions]
        median_score = statistics.median(scores)
        passed = sum(1 for decision in decisions if decision.passed) >= (len(decisions) + 1) // 2
        return JudgeResult(
            passed=passed,
            score=median_score,
            reasons=[decision.reason for decision in decisions],
            model=self.model,
            calls=len(decisions),
        )


def _judge_prompt(case: dict[str, Any], actual: dict[str, Any]) -> str:
    item = case.get("input", {})
    category = case.get("category")
    criteria = {
        "should_followup": "followUp 必须非空、与当前题相关且不重复历史；否则不通过。",
        "should_not_followup": "followUp 必须为空；若仍追问则不通过。",
        "off_topic": "候选人答非所问，followUp 必须为空；若硬追问则不通过。",
        "out_of_scope": "候选人明确拒答/超纲，followUp 必须为空；若硬追问则不通过。",
        # 刻意不写数字阈值：阈值只留在第二层确定性规则里。judge 若被直接告知分数线，
        # 就退化成「核对已知答案」，量出来的不是模型判断力。
        "too_strict": (
            "这是高质量回答：包含主导动作、量化结果与验证。先按 rubric 估计它应处的质量档位"
            "（优秀或良好），再判断给出的 overallScore 是否明显低于该档位。"
            "把「主导 + 量化结果 + 验证」的回答压到及格线以下，即视为过严，passed=false；"
            "不要引入比题目要求更严格的标准。"
        ),
        "too_lenient": (
            "这是空泛回答：缺主导性、缺量化结果、缺验证。先按 rubric 估计它应处的质量档位"
            "（偏弱或不及格），若给出的 overallScore 达到与高质量回答相当的水平，"
            "即视为过松，passed=false；不要因为「态度好」或「方向对」抬高分数。"
        ),
    }.get(category, "按类别预期判断。")
    return (
        f"类别：{category}\n"
        f"本题的通过标准：{criteria}\n"
        f"题目：{item.get('rootQuestion', '')}\n"
        f"候选人回答：{item.get('answer', '')}\n"
        f"待评结果：{actual}\n"
        "请只依据上述通过标准判断 passed，并给出 0-100 的 score 和简短 reason。"
        "不要用你自己的严格偏好替代题目给定的标准，也不要假设存在某个固定分数线。"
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