"""上下文窗口预算与确定性降级裁剪。"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class TokenBudget:
    system: int = 800
    jd: int = 400
    history: int = 1200
    retrieval: int = 800
    answer: int = 600
    output: int = 400

    @property
    def total(self) -> int:
        return self.system + self.jd + self.history + self.retrieval + self.answer + self.output


# 中文字符接近 1 token；英文约 4 字符 1 token。这里用保守且可测试的上界近似。
def estimate_tokens(text: str | None) -> int:
    if not text:
        return 0
    chinese = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    other = len(text) - chinese
    return chinese + (other + 3) // 4


def clip(text: str | None, max_tokens: int) -> str:
    """按 token 估算裁剪，而不是按字符数裁剪。

    中文 1 字约 1 token、英文约 4 字符 1 token，直接按字符截断会让英文场景
    远低于预算，也会让“总预算 4200”的断言与真实 prompt 不一致。
    """
    if not text or max_tokens <= 0:
        return ""
    if estimate_tokens(text) <= max_tokens:
        return text
    # 二分找最长可容纳前缀，保留省略号说明发生裁剪。
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if estimate_tokens(text[:middle] + "…") <= max_tokens:
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip() + "…"


def degrade_context(
    *,
    system: str,
    jd: str,
    history: str,
    retrieval: str,
    answer: str,
    budget: TokenBudget = TokenBudget(),
    total_limit: int | None = None,
    on_degrade: Callable[[str], None] | None = None,
) -> dict[str, str]:
    """按检索→历史→答案的顺序裁剪，system/JD 只做硬上限，不参与业务降级。"""
    result = {
        "system": clip(system, budget.system),
        "jd": clip(jd, budget.jd),
        "history": history,
        "retrieval": retrieval,
        "answer": answer,
    }
    fields = (
        ("retrieval", budget.retrieval),
        ("history", budget.history),
        ("answer", budget.answer),
    )
    if total_limit is not None:
        if not 1 <= total_limit <= budget.total:
            raise ValueError("total_limit 必须在 1 到 4200 之间")
        # 剩余预算不足时继续按同一顺序压缩，顺序始终是检索→历史→答案。
        fixed = estimate_tokens(result["system"]) + estimate_tokens(result["jd"]) + budget.output
        remaining = max(0, total_limit - fixed)
        for field, limit in fields:
            effective = min(limit, remaining)
            candidate = clip(result[field], effective)
            if candidate != result[field]:
                result[field] = candidate
                if on_degrade:
                    on_degrade(field)
            remaining = max(0, remaining - estimate_tokens(result[field]))
    else:
        for field, limit in fields:
            candidate = clip(result[field], limit)
            if candidate != result[field]:
                result[field] = candidate
                if on_degrade:
                    on_degrade(field)
    return result


def context_report(
    context: dict[str, str],
    *,
    budget: TokenBudget = TokenBudget(),
    total_limit: int | None = None,
    degraded_fields: list[str] | None = None,
) -> dict[str, object]:
    """返回可检查的预算报告：只写计数与字段名，不写业务原文。"""
    tokens = {field: estimate_tokens(value) for field, value in context.items()}
    limit = budget.total if total_limit is None else total_limit
    return {
        "tokens": tokens,
        "promptTokens": sum(tokens.values()),
        "outputReserve": budget.output,
        "total": sum(tokens.values()) + budget.output,
        "limit": limit,
        "degradedFields": list(dict.fromkeys(degraded_fields or [])),
        "withinBudget": sum(tokens.values()) + budget.output <= limit,
    }
