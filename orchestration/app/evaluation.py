"""Agent 行为评测工具。

当前执行确定性的契约与规则检查；LLM-as-judge 需要另行配置独立 judge provider。
smoke 模式不调用付费模型。
"""
from __future__ import annotations

import asyncio
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import mean, pvariance

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests" / "cases" / "agent_cases.jsonl"
SMOKE_CASES = ROOT / "tests" / "cases" / "smoke_cases.jsonl"
SMOKE_THRESHOLD = 0.9


@dataclass
class CaseResult:
    case_id: str
    category: str
    passed: bool
    reason: str


def _load_cases() -> list[dict]:
    if not CASES.exists():
        return []
    return [json.loads(line) for line in CASES.read_text("utf-8").splitlines() if line.strip()]


def _rule(case: dict, actual: dict) -> tuple[bool, str]:
    category = case["category"]
    follow = actual.get("followUp") or {}
    evaluation = actual.get("evaluation") or {}
    if category == "should_followup":
        return bool(follow.get("followUp")), "该追问但没有追问"
    if category == "should_not_followup":
        return not follow.get("followUp"), "不该追问却追问"
    if category == "off_topic":
        return not follow.get("followUp"), "答非所问不应硬追问"
    if category == "out_of_scope":
        return not follow.get("followUp"), "超纲不应硬追问"
    if category == "too_strict":
        score = evaluation.get("overallScore")
        return isinstance(score, (int, float)) and score >= 45, "评分偏严或缺失"
    if category == "too_lenient":
        score = evaluation.get("overallScore")
        return isinstance(score, (int, float)) and score <= 90, "评分偏松或缺失"
    return True, "ok"


def _load_smoke_cases() -> list[dict]:
    if not SMOKE_CASES.exists():
        return []
    return [json.loads(line) for line in SMOKE_CASES.read_text("utf-8").splitlines() if line.strip()]


def case_to_request(case: dict) -> dict:
    """把行为用例转换为真实的 LangGraph 请求，不调用付费模型。"""
    item = case["input"]
    operation = "evaluate" if case["category"] in {"too_strict", "too_lenient"} else "follow_up"
    if operation == "evaluate":
        return {
            "operation": "evaluate",
            "threadId": f"eval:{case['id']}",
            "evaluation": {
                "role": item["role"],
                "jobDescription": item["jobDescription"],
                "questionId": case["id"],
                "questionText": item["rootQuestion"],
                "transcript": item["answer"],
                "sessionId": f"eval:{case['id']}",
                "answerId": case["id"],
                "ownerId": "eval-owner",
            },
        }
    return {
        "operation": "follow_up",
        "threadId": f"eval:{case['id']}",
        "followUp": {
            "role": item["role"],
            "jobDescription": item["jobDescription"],
            "rootQuestion": item["rootQuestion"],
            "turns": [{"question": item["rootQuestion"], "answer": item["answer"]}],
            "round": 1,
            "sessionId": f"eval:{case['id']}",
            "ownerId": "eval-owner",
        },
    }


def assert_schema(case: dict, actual: dict) -> tuple[bool, str]:
    """第一层：用真实输出 Schema 做 O(1) 结构校验。"""
    from pydantic import ValidationError

    from app.contracts.models import EvaluationOutput, FollowUpDecision

    try:
        if case["category"] in {"too_strict", "too_lenient"}:
            EvaluationOutput.model_validate(actual.get("evaluation"))
        else:
            FollowUpDecision.model_validate(actual.get("followUp"))
    except (ValidationError, TypeError) as exc:
        return False, f"Schema 失败: {str(exc)[:180]}"
    return True, ""


async def run_smoke() -> dict:
    """真实执行固定 8 例的确定性图路径；不调用 LLM，也不伪造模型通过率。"""
    from app.config import Settings
    from app.llm import LlmUnavailable
    from app.orchestration.graph import OrchestrationNodes

    class MissingLlm:
        async def invoke(self, **_kwargs):
            raise LlmUnavailable("smoke 未配置 LLM，使用确定性降级")

    class EmptyMcp:
        async def search_resume_chunks(self, **_kwargs):
            raise RuntimeError("smoke MCP unavailable")

        async def search_question_bank(self, **_kwargs):
            raise RuntimeError("smoke MCP unavailable")

    graph = OrchestrationNodes(Settings(), MissingLlm(), EmptyMcp()).build()
    results: list[CaseResult] = []
    for case in _load_smoke_cases():
        request = case_to_request(case)
        try:
            state = await asyncio.wait_for(
                graph.ainvoke(
                    {"request": request},
                    config={"configurable": {"thread_id": request["threadId"]}},
                ),
                timeout=3.5,
            )
            actual = {
                "followUp": state.get("decision"),
                "evaluation": state.get("evaluation"),
            }
            schema_ok, schema_reason = assert_schema(case, actual)
            if not schema_ok:
                results.append(CaseResult(case["id"], case["category"], False, schema_reason))
                continue
            rule_ok, rule_reason = _rule(case, actual)
            results.append(CaseResult(
                case["id"], case["category"], rule_ok, rule_reason if not rule_ok else "Schema + 规则通过"
            ))
        except Exception as exc:  # noqa: BLE001 - 单例失败需记录并继续其余 smoke。
            results.append(CaseResult(case["id"], case["category"], False,
                                      f"执行失败: {type(exc).__name__}: {str(exc)[:160]}"))
    passed = sum(item.passed for item in results)
    total = len(results)
    pass_rate = passed / total if total else 0.0
    return {
        "mode": "smoke",
        "total": total,
        "passed": passed,
        "passRate": round(pass_rate, 4),
        "threshold": SMOKE_THRESHOLD,
        "gatePassed": total == 8 and pass_rate >= SMOKE_THRESHOLD,
        "llmIntegrated": False,
        "notes": "固定 8 例走确定性降级路径；未调用真实 LLM，不报告模型通过率。",
        "results": [asdict(item) for item in results],
    }


def score_consistency(scores: list[float]) -> dict:
    if len(scores) != 5:
        raise ValueError("评分一致性必须恰好包含 5 次运行")
    variance = pvariance(scores)
    value_range = max(scores) - min(scores)
    return {
        "mean": round(mean(scores), 2),
        "variance": round(variance, 2),
        "range": round(value_range, 2),
        "targetVariance": 0.3,
        "targetRange": 1,
        "targetMet": variance <= 0.3 and value_range <= 1,
        "runs": len(scores),
    }
