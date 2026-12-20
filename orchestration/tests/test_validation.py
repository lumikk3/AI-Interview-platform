"""模型输出 Schema → 规则 → 一致性 → 一次 repair 的测试。"""
from __future__ import annotations

import pytest

from app.contracts.models import CiteSpan, EvaluationOutput, FollowUpDecision
from app.validation import OutputValidationError, _followup_rules, validate_and_repair


class LlmResult:
    def __init__(self, payload, raw="{}"):
        self.payload = payload
        self.raw = raw


class RepairLlm:
    def __init__(self, payload):
        self.payload = payload
        self.calls = 0
        self.last_user = ""

    async def invoke(self, **kwargs):
        self.calls += 1
        self.last_user = kwargs["user"]
        return LlmResult(self.payload)


def _evaluation(overall: float, quote: str) -> EvaluationOutput:
    return EvaluationOutput(
        overallScore=overall,
        scores={
            "relevance": 80, "completeness": 80, "professionalism": 80,
            "starStructure": 80, "logic": 80,
        },
        delivery={"speechRateCharactersPerMinute": 0, "pauseCount": 0,
                  "totalPauseSeconds": 0, "fillerWordCount": 0},
        improvementSuggestions=["补充量化结果"],
        sampleAnswer="我通过唯一键保证幂等。",
        evidence=[{"dimension": "logic", "quote": quote, "startSeconds": 0, "endSeconds": 1}],
    )


@pytest.mark.asyncio
async def test_valid_followup_skips_repair():
    llm = RepairLlm(FollowUpDecision(followUp=None, reason="ok"))
    parsed, repaired, report = await validate_and_repair(
        initial=FollowUpDecision(followUp="请补充具体指标", reason="缺少量化"),
        schema=FollowUpDecision, kind="follow_up", llm=llm, system="s", user="u",
        history=[{"question": "你如何设计幂等？", "answer": "唯一键"}],
    )
    assert parsed.followUp == "请补充具体指标"
    assert repaired is None
    assert report.repaired is False
    assert llm.calls == 0


def test_should_followup_must_match_followup_presence():
    with pytest.raises(OutputValidationError, match="shouldFollowUp"):
        _followup_rules(
            FollowUpDecision(shouldFollowUp=True, followUp=None, reason="矛盾"),
            history=[],
            answer="候选人回答",
        )
    with pytest.raises(OutputValidationError, match="shouldFollowUp"):
        _followup_rules(
            FollowUpDecision(shouldFollowUp=False, followUp="再问一句", reason="矛盾"),
            history=[],
            answer="候选人回答",
        )


def test_cite_span_must_be_verbatim_from_current_answer():
    answer = "我通过唯一键和状态机保证幂等，最终失败率降到千分之五。"
    with pytest.raises(OutputValidationError, match="citeSpan.quote"):
        _followup_rules(
            FollowUpDecision(shouldFollowUp=True, followUp="失败率怎么测的？", reason="缺证据",
                             citeSpan=CiteSpan(quote="回答里没有这句", start=0, end=8)),
            history=[], answer=answer,
        )
    with pytest.raises(OutputValidationError, match="越界"):
        _followup_rules(
            FollowUpDecision(shouldFollowUp=True, followUp="失败率怎么测的？", reason="缺证据",
                             citeSpan=CiteSpan(quote="失败率降到千分之五", start=30, end=9999)),
            history=[], answer=answer,
        )
    _followup_rules(
        FollowUpDecision(shouldFollowUp=True, followUp="失败率怎么测的？", reason="缺证据",
                         citeSpan=CiteSpan(quote="最终失败率降到千分之五", start=15, end=26)),
        history=[], answer=answer,
    )


@pytest.mark.asyncio
async def test_consistency_failure_repairs_once_then_passes():
    transcript = "我使用唯一键并增加状态机，最终失败率降到千分之五。"
    llm = RepairLlm(_evaluation(80, "失败率降到千分之五"))
    parsed, repaired, report = await validate_and_repair(
        initial=_evaluation(20, "回答里没有这句话"),
        schema=EvaluationOutput, kind="evaluate", llm=llm, system="s", user="u",
        transcript=transcript,
    )
    assert parsed.overallScore == 80
    assert repaired is not None
    assert report.repaired is True
    assert llm.calls == 1
    assert "evidence.quote" in llm.last_user


@pytest.mark.asyncio
async def test_repair_only_once_then_reject_inconsistent_output():
    llm = RepairLlm(_evaluation(20, "仍未引用原文"))
    with pytest.raises(OutputValidationError, match="一致性校验失败"):
        await validate_and_repair(
            initial=_evaluation(80, "错误引用"),
            schema=EvaluationOutput, kind="evaluate", llm=llm, system="s", user="u",
            transcript="这是一段真实回答。",
        )
    assert llm.calls == 1
