"""消融脚本的纯函数：变量置换、汇总口径与门禁。"""
from __future__ import annotations

import pytest

from ablation import VARIANTS, _no_guard, _no_repair, _percentile, _summary
from app.validation import OutputValidationError


def test_percentile_is_nearest_rank_and_handles_empty():
    assert _percentile([], 0.95) == 0.0
    assert _percentile([10.0], 0.95) == 10.0
    assert _percentile([10.0, 20.0, 30.0, 40.0], 0.5) == 20.0
    assert _percentile([10.0, 20.0, 30.0, 40.0], 0.95) == 40.0


def test_summary_counts_rates_and_failures_not_only_pass_rate():
    records = [
        {"variant": "baseline", "caseId": "a", "category": "should_followup", "passed": True,
         "reason": "", "wallMs": 100, "traceMs": 90, "promptTokens": 1000, "degraded": False,
         "repaired": False, "withinBudget": True, "toolMode": "static", "toolCalls": 1},
        {"variant": "baseline", "caseId": "b", "category": "too_lenient", "passed": False,
         "reason": "该给合理分数却压得过低", "wallMs": 300, "traceMs": 280, "promptTokens": 3000,
         "degraded": True, "repaired": True, "withinBudget": False, "toolMode": "static",
         "toolCalls": 0},
    ]
    summary = _summary(records)
    assert summary["total"] == 2
    assert summary["passRate"] == 0.5
    assert summary["degradedRate"] == 0.5
    assert summary["repairedRate"] == 0.5
    assert summary["overBudgetRate"] == 0.5
    assert summary["p95Ms"] == 300
    assert summary["meanPromptTokens"] == 2000.0
    assert [item["caseId"] for item in summary["failures"]] == ["b"]


async def test_no_repair_fails_on_first_invalid_output_instead_of_retrying():
    from app.contracts.models import FollowUpDecision

    with pytest.raises(OutputValidationError):
        await _no_repair(
            initial={"shouldFollowUp": True, "followUp": None, "reason": "矛盾"},
            schema=FollowUpDecision, kind="follow_up", llm=None, system="", user="",
            transcript="回答", history=[],
        )


def test_no_guard_variant_only_disables_the_deterministic_gate():
    from app.contracts.models import FollowUpDecision

    decision = FollowUpDecision(shouldFollowUp=True, followUp="请补充指标")
    guarded, applied = _no_guard(decision, "最终把失败率降到千分之五，并通过演练验证。")
    assert applied is False
    assert guarded.followUp == "请补充指标"


def test_variants_are_unique_and_cover_the_four_axes():
    names = [item.name for item in VARIANTS]
    assert len(names) == len(set(names))
    # baseline + 闸门 / repair / 预算 / 工具选择，各一条，且只有工具选择改设置。
    assert names[0] == "baseline"
    assert {"no_guard", "no_repair", "no_budget", "tool_llm"} <= set(names)
    assert only_tool_variant_changes_settings()


def only_tool_variant_changes_settings() -> bool:
    changed = [item.name for item in VARIANTS if item.settings]
    return changed == ["tool_llm"]