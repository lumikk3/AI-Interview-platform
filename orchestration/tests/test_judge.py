"""独立 judge、full 评测无凭证边界与规则层测试。"""
from __future__ import annotations

import asyncio

import pytest

from app.config import Settings
from app.evaluation import _rule
from app.judge import JudgeUnavailable, MockJudge, OpenAIJudge, _judge_prompt
from evaluate import run_consistency, run_full


def _case(category: str = "should_followup", answer: str = "我会用唯一键保证幂等。") -> dict:
    return {
        "id": "case-1", "category": category,
        "input": {
            "role": "后端工程师", "jobDescription": "高并发",
            "rootQuestion": "如何做幂等？", "answer": answer,
            "turns": [{"question": "如何做幂等？", "answer": answer}],
        },
    }


def test_openai_judge_requires_independent_provider():
    judge = OpenAIJudge(Settings(judge_base_url=None, judge_api_key=None))
    with pytest.raises(JudgeUnavailable, match="未配置"):
        asyncio.run(judge.judge(case=_case(), actual={}, generation_model="qwen-plus"))


def test_openai_judge_rejects_same_model_before_network_call():
    judge = OpenAIJudge(Settings(
        judge_base_url="http://127.0.0.1:1", judge_api_key="dummy",
        judge_model="same-model",
    ))
    with pytest.raises(JudgeUnavailable, match="同源"):
        asyncio.run(judge.judge(case=_case(), actual={}, generation_model="same-model"))


def test_judge_prompt_contains_case_and_actual():
    prompt = _judge_prompt(_case(), {"followUp": {"followUp": "请补充指标"}})
    assert "如何做幂等" in prompt
    assert "请补充指标" in prompt
    assert "passed" in prompt


def test_mock_judge_is_explicitly_mock():
    result = asyncio.run(MockJudge().judge(
        case=_case("should_followup"),
        actual={"followUp": {"followUp": "请补充指标"}},
        generation_model="qwen-plus",
    ))
    assert result.passed is True
    assert result.model == "mock-judge"


def test_rule_rejects_should_followup_mismatch_and_bad_cite_span():
    case = _case()
    bad_should = {"followUp": {"shouldFollowUp": False, "followUp": "请补充指标"}}
    ok, reason = _rule(case, bad_should)
    assert ok is False
    assert "shouldFollowUp" in reason

    bad_cite = {"followUp": {
        "shouldFollowUp": True, "followUp": "请补充指标",
        "citeSpan": {"quote": "回答中不存在的句子", "start": 0, "end": 5},
    }}
    ok, reason = _rule(case, bad_cite)
    assert ok is False
    assert "citeSpan" in reason


def test_full_is_not_run_without_credentials(tmp_path, monkeypatch):
    import evaluate

    report = tmp_path / "full.md"
    monkeypatch.setattr(evaluate, "REPORT", report)
    result = asyncio.run(run_full(Settings(llm_base_url=None, llm_api_key=None)))
    assert result["status"] == "not_run"
    assert "未配置" in result["reason"]
    assert "not_run" in report.read_text("utf-8")


def test_consistency_is_not_run_without_credentials():
    result = asyncio.run(run_consistency(Settings(llm_base_url=None, llm_api_key=None)))
    assert result["status"] == "not_run"


def test_human_review_sample_is_ten_percent_and_unreviewed():
    import evaluate

    cases = [{"id": f"c{i}", "category": "should_followup"} for i in range(30)]
    sample = evaluate._human_sample(cases)
    assert len(sample) == 3
    assert all(item["reviewed"] is False for item in sample)