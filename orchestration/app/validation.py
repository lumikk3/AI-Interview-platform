"""模型输出的校验链：Schema → 规则 → 一致性 → repair 最多一次。

这里只做单轮决策的快速失败，不替代 Java 的 EvaluationResultValidator。
所有规则都是确定性的，因此测试和无 LLM 的 smoke 都能重复执行。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from app.contracts.models import EvaluationOutput, FollowUpDecision


class OutputValidationError(ValueError):
    """模型输出无法通过 Schema、规则或一致性校验。"""


@dataclass(frozen=True)
class ValidationReport:
    schema: str
    rules: str
    consistency: str
    repaired: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "rules": self.rules,
            "consistency": self.consistency,
            "repaired": self.repaired,
        }


def _jsonable(payload: Any) -> dict[str, Any]:
    if isinstance(payload, BaseModel):
        return payload.model_dump()
    if isinstance(payload, dict):
        return payload
    raise OutputValidationError("模型输出必须是 JSON object")


def _schema(payload: Any, schema: type[BaseModel]) -> BaseModel:
    try:
        return schema.model_validate(_jsonable(payload))
    except (ValidationError, TypeError, ValueError) as exc:
        raise OutputValidationError(f"Schema 校验失败: {str(exc)[:240]}") from exc


def _followup_rules(payload: FollowUpDecision, history: list[dict[str, str]],
                    answer: str = "") -> None:
    question = (payload.followUp or "").strip()
    expected = bool(question)
    if payload.shouldFollowUp is not None and payload.shouldFollowUp != expected:
        raise OutputValidationError(
            f"规则校验失败: shouldFollowUp={payload.shouldFollowUp} 与 followUp={question!r} 不一致"
        )
    if not question:
        return
    if len(question) > 60:
        raise OutputValidationError("规则校验失败: followUp 超过 60 字")
    normalized = re.sub(r"\s+", "", question)
    previous = {
        re.sub(r"\s+", "", str(turn.get("question", "")))
        for turn in history
        if isinstance(turn, dict)
    }
    if normalized in previous:
        raise OutputValidationError("规则校验失败: followUp 重复了历史问题")
    cite = payload.citeSpan
    if cite is not None and cite.quote.strip():
        quote = cite.quote.strip()
        if quote not in (answer or ""):
            raise OutputValidationError("一致性校验失败: citeSpan.quote 未逐字出现在当前回答中")
        if cite.end < cite.start or cite.end > max(len(answer or ""), 1):
            raise OutputValidationError("一致性校验失败: citeSpan 起止位置越界")


def _evaluation_rules(payload: EvaluationOutput, transcript: str) -> None:
    expected = sum(payload.scores.model_dump().values()) / 5
    if abs(payload.overallScore - expected) > 12:
        raise OutputValidationError(
            f"一致性校验失败: overallScore={payload.overallScore} 与五维均分 {expected:.1f} 偏差过大"
        )
    compact_answer = (transcript or "").strip()
    for evidence in payload.evidence:
        quote = (evidence.quote or "").strip()
        if quote and quote not in compact_answer:
            raise OutputValidationError("一致性校验失败: evidence.quote 未逐字出现在回答中")
    for suggestion in payload.improvementSuggestions:
        if not suggestion.strip():
            raise OutputValidationError("规则校验失败: improvementSuggestions 不能包含空项")
    if not math.isfinite(payload.overallScore):
        raise OutputValidationError("规则校验失败: overallScore 必须为有限数字")


def _repair_hint(error: OutputValidationError, kind: str) -> str:
    if kind == "follow_up":
        return (
            "上一次输出未通过本地校验：" + str(error) +
            "。请只修正输出格式和一致性，不要改变业务事实；只返回符合 schema 的 JSON。"
        )
    return (
        "上一次输出未通过本地校验：" + str(error) +
        "。请修正总分与五维均分偏差，并确保 evidence.quote 逐字来自候选人回答；"
        "只返回符合 schema 的 JSON。"
    )


async def validate_and_repair(
    *,
    initial: Any,
    schema: type[BaseModel],
    kind: str,
    llm: Any,
    system: str,
    user: str,
    transcript: str = "",
    history: list[dict[str, str]] | None = None,
) -> tuple[BaseModel, Any, ValidationReport]:
    """执行完整校验链；失败时调用一次 repair，再失败就抛出异常。"""
    history = history or []
    first_error: OutputValidationError | None = None
    try:
        parsed = _schema(initial, schema)
        if kind == "follow_up":
            _followup_rules(parsed, history, transcript)  # type: ignore[arg-type]
        else:
            _evaluation_rules(parsed, transcript)  # type: ignore[arg-type]
        return parsed, None, ValidationReport(schema="ok", rules="ok", consistency="ok")
    except OutputValidationError as exc:
        first_error = exc

    repair_user = user + "\n\n" + _repair_hint(first_error, kind)
    result = await llm.invoke(system=system, user=repair_user, schema=schema)
    repaired = _schema(result.payload, schema)
    if kind == "follow_up":
        _followup_rules(repaired, history, transcript)  # type: ignore[arg-type]
    else:
        _evaluation_rules(repaired, transcript)  # type: ignore[arg-type]
    return repaired, result, ValidationReport(
        schema="repaired",
        rules="repaired",
        consistency="repaired",
        repaired=True,
    )
