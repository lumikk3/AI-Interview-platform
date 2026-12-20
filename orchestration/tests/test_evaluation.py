"""评测门禁、规则和评分一致性测试。"""
from __future__ import annotations

import pytest

from app.evaluation import run_smoke, score_consistency


async def test_smoke_executes_eight_cases_and_passes_gate():
    result = await run_smoke()
    assert result["total"] == 8
    assert result["gatePassed"] is True
    assert result["passRate"] >= 0.9
    assert result["llmIntegrated"] is False


def test_score_consistency_requires_exactly_five_runs():
    with pytest.raises(ValueError, match="恰好包含 5"):
        score_consistency([70, 70, 70, 70])


def test_score_consistency_reports_target_metrics():
    report = score_consistency([70, 71, 70, 70, 71])
    assert report["mean"] == 70.4
    assert report["variance"] == 0.24
    assert report["range"] == 1
    assert report["targetMet"] is True


def test_score_consistency_flags_unstable_scores():
    report = score_consistency([60, 70, 80, 75, 65])
    assert report["targetMet"] is False
