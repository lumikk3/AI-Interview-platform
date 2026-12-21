"""Agent 行为评测 CLI：smoke 固定 8 例，full 需真实生成模型 + 独立 judge。"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import Settings
from app.evaluation import (
    _load_cases,
    _rule,
    assert_schema,
    case_to_request,
    run_smoke,
    score_consistency,
)
from app.judge import build_judge
from app.llm import StructuredLlm
from app.orchestration.graph import OrchestrationNodes

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "reports" / "full-report.md"
CONSISTENCY_REPORT = ROOT / "reports" / "consistency.md"
HUMAN_REVIEW = ROOT / "reports" / "human-review.jsonl"
SMOKE_THRESHOLD = 0.9


class EmptyMcp:
    """full 评测只评决策行为，不伪造 MCP 可用性。"""

    async def search_resume_chunks(self, **_kwargs):
        raise RuntimeError("full 评测未启用 MCP")

    async def search_question_bank(self, **_kwargs):
        raise RuntimeError("full 评测未启用 MCP")


def _actual(state: dict[str, Any]) -> dict[str, Any]:
    return {"followUp": state.get("decision"), "evaluation": state.get("evaluation")}


def _case_digest(case: dict) -> str:
    """用例内容指纹：用例被改写后，旧的「已复核」不能再算数。"""
    import hashlib

    payload = json.dumps({"id": case.get("id"), "input": case.get("input")},
                         ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def _existing_human_review(cases: list[dict]) -> list[dict]:
    """只认仍然对得上当前用例的复核记录；用例变了就重新抽样为未复核。"""
    if not HUMAN_REVIEW.exists():
        return []
    rows = [json.loads(line) for line in HUMAN_REVIEW.read_text("utf-8").splitlines() if line.strip()]
    digests = {_case_digest(case): case.get("id") for case in cases}
    valid = [row for row in rows
             if row.get("caseDigest") and digests.get(row["caseDigest"]) == row.get("caseId")]
    return valid if len(valid) == len(rows) and valid else []


def _human_sample(cases: list[dict]) -> list[dict]:
    # 10% ≈ 3 例；固定按每 10 个取一个，保证可复现。
    sample = cases[::10][:3]
    return [
        {"caseId": case["id"], "category": case["category"], "reviewed": False,
         "reviewer": None, "caseDigest": _case_digest(case),
         "note": "待人工抽检：核对 judge 结论与规则结论是否一致"}
        for case in sample
    ]


def _not_run(status: dict[str, Any], reason: str) -> dict[str, Any]:
    status.update(status="not_run", reason=reason)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(
        "# Agent 行为评测报告\n\n"
        f"- 生成时间：{datetime.now(UTC).isoformat()}\n"
        "- 运行状态：**not_run**\n"
        f"- 原因：{reason}\n"
        "- 通过率：N/A（未执行真实 LLM / 独立 judge，禁止伪造）\n"
        "- 用例总数：30（6 类 × 5 例）\n"
        "- 人工抽检：未生成（未执行）\n",
        "utf-8",
    )
    status["report"] = str(REPORT)
    return status


def _full_report(result: dict[str, Any]) -> str:
    lines = [
        "# Agent 行为评测报告",
        "",
        f"- 生成时间：{datetime.now(UTC).isoformat()}",
        f"- 运行状态：**{result['status']}**",
        "- 模式：full（30 例，三层断言）",
        f"- 生成模型：`{result.get('generationModel', 'N/A')}`",
        f"- judge 模型：`{result.get('judgeModel', 'N/A')}`",
        f"- judge 与生成模型不同源：{result.get('differentSource', False)}",
        f"- 通过率：{result.get('passRate', 'N/A')}",
        f"- 门禁（90%）：{result.get('gatePassed', False)}",
        f"- 人工抽检（10%，3 例）：{'3/3 已人工复核' if result.get('humanReviewed') else '待人工填写，未自动置 true'}",
        f"- MCP：{result.get('mcp', 'disabled')}",
        "",
        "## 分类覆盖与通过率",
        "",
        "| 类别 | 用例数 | 通过 | 通过率 |",
        "| --- | ---: | ---: | ---: |",
    ]
    for category, stats in result.get("categories", {}).items():
        lines.append(
            f"| `{category}` | {stats['total']} | {stats['passed']} | {stats['passRate']} |"
        )
    lines.extend([
        "",
        "## 三层断言",
        "",
        "1. Schema：Pydantic 结构、类型、必填与范围。",
        "2. 规则：是否该追问、是否重复、citeSpan 是否来自当前答案、评分区间。",
        "3. LLM-as-judge：独立 provider、温度 0、两次取中位数。",
        "",
        "## Top5 失败案例",
        "",
    ])
    failures = result.get("failures", [])[:5]
    if failures:
        for failure in failures:
            lines.append(f"- `{failure['caseId']}`（{failure['category']}）：{failure['reason']}")
    else:
        lines.append("- 无（或未执行）")
    lines.extend([
        "",
        "## 说明",
        "",
        "- 本报告只记录真实执行结果；未配置凭证时状态为 `not_run`，不产生通过率。",
        "- 人工抽检样本见 `reports/human-review.jsonl`，未复核前不得把 judge 结论当成最终结论。",
    ])
    return "\n".join(lines) + "\n"


async def run_full(settings: Settings, *, gate: bool = False) -> dict[str, Any]:
    """30 例真实评测；无生成/ judge 凭证时返回 not_run，绝不伪造。"""
    status: dict[str, Any] = {
        "mode": "full",
        "generationModel": settings.llm_model,
        "judgeModel": settings.judge_model,
        "mcp": "disabled",
    }
    if not settings.llm_base_url or not settings.llm_api_key:
        return _not_run(status, "未配置 PYTHON_LLM_BASE_URL / PYTHON_LLM_API_KEY")
    judge = build_judge(settings)
    if judge is None:
        return _not_run(status, "未配置独立 judge provider（PYTHON_JUDGE_*）")
    if judge.model == settings.llm_model:
        return _not_run(status, "judge 与生成模型同源，拒绝执行")
    status["differentSource"] = True

    cases = _load_cases()
    graph = OrchestrationNodes(settings, StructuredLlm(settings), EmptyMcp()).build()
    results: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    for case in cases:
        request = case_to_request(case)
        try:
            state = await asyncio.wait_for(
                graph.ainvoke({"request": request},
                              config={"configurable": {"thread_id": request["threadId"]}}),
                timeout=settings.decision_timeout_seconds,
            )
            actual = _actual(state)
            schema_ok, schema_reason = assert_schema(case, actual)
            rule_ok, rule_reason = _rule(case, actual) if schema_ok else (False, "Schema 未通过")
            try:
                judged = await judge.judge(
                    case=case, actual=actual, generation_model=settings.llm_model,
                )
                judge_ok, judge_reason = judged.passed, "；".join(judged.reasons)
            except Exception as exc:  # noqa: BLE001 - 记录单例失败并继续
                judge_ok, judge_reason = False, f"judge 失败: {type(exc).__name__}: {exc}"
            passed = schema_ok and rule_ok and judge_ok
            reason = schema_reason or rule_reason or judge_reason
            results.append({
                "caseId": case["id"], "category": case["category"], "passed": passed,
                "schema": schema_ok, "rule": rule_ok, "judge": judge_ok,
                "reason": reason if not passed else "schema+rule+judge 通过",
            })
            if not passed:
                failures.append({"caseId": case["id"], "category": case["category"],
                                 "reason": reason})
        except Exception as exc:  # noqa: BLE001 - 单例失败不能中断其余 29 例
            results.append({"caseId": case["id"], "category": case["category"],
                            "passed": False, "schema": False, "rule": False, "judge": False,
                            "reason": f"执行失败: {type(exc).__name__}: {exc}"})
            failures.append({"caseId": case["id"], "category": case["category"],
                             "reason": f"执行失败: {type(exc).__name__}"})

    passed = sum(1 for item in results if item["passed"])
    total = len(results)
    pass_rate = round(passed / total, 4) if total else 0.0
    categories: dict[str, dict[str, Any]] = {}
    for category in {item["category"] for item in results}:
        subset = [item for item in results if item["category"] == category]
        category_passed = sum(1 for item in subset if item["passed"])
        categories[category] = {
            "total": len(subset), "passed": category_passed,
            "passRate": round(category_passed / len(subset), 4),
        }
    # 已有人工记录时保留，但仅当它们对得上当前用例内容；换了数据集就重新抽样。
    existing = _existing_human_review(cases)
    sample = existing or _human_sample(cases)
    HUMAN_REVIEW.parent.mkdir(parents=True, exist_ok=True)
    if not existing:
        HUMAN_REVIEW.write_text(
            "\n".join(json.dumps(item, ensure_ascii=False) for item in sample) + "\n", "utf-8")
    status.update({
        "status": "completed",
        "total": total,
        "passed": passed,
        "passRate": pass_rate,
        "gatePassed": total == 30 and pass_rate >= SMOKE_THRESHOLD,
        "categories": categories,
        "failures": failures,
        "results": results,
        "humanReviewed": bool(sample) and all(item.get("reviewed") for item in sample),
        "humanSample": sample,
    })
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(_full_report(status), "utf-8")
    status["report"] = str(REPORT)
    return status


async def run_consistency(settings: Settings, *, case_id: str = "too_lenient-01") -> dict[str, Any]:
    """同一回答跑 5 次评分，报告均值/方差/极差；无凭证则 not_run。"""
    if not settings.llm_base_url or not settings.llm_api_key:
        return {"mode": "consistency", "status": "not_run",
                "reason": "未配置 PYTHON_LLM_BASE_URL / PYTHON_LLM_API_KEY"}
    cases = {case["id"]: case for case in _load_cases()}
    case = cases.get(case_id)
    if case is None or case["category"] not in {"too_strict", "too_lenient"}:
        return {"mode": "consistency", "status": "not_run",
                "reason": f"case_id 必须是评分用例: {case_id}"}
    graph = OrchestrationNodes(settings, StructuredLlm(settings), EmptyMcp()).build()
    request = case_to_request(case)
    scores: list[float] = []
    for run in range(5):
        thread_id = f"consistency:{case_id}:{run}"
        request["threadId"] = thread_id
        state = await asyncio.wait_for(
            graph.ainvoke({"request": request}, config={"configurable": {"thread_id": thread_id}}),
            timeout=settings.decision_timeout_seconds,
        )
        score = (state.get("evaluation") or {}).get("overallScore")
        if not isinstance(score, (int, float)):
            return {"mode": "consistency", "status": "not_run",
                    "reason": f"第 {run + 1} 次未返回有效评分"}
        scores.append(float(score))
    report = score_consistency(scores)
    message = [
        "# 评分一致性报告",
        "",
        f"- 生成时间：{datetime.now(UTC).isoformat()}",
        f"- 用例：`{case_id}`",
        f"- 模型：`{settings.llm_model}`",
        "- 运行次数：5",
        f"- 均值：{report['mean']}",
        f"- 方差：{report['variance']}（目标 ≤ {report['targetVariance']}）",
        f"- 极差：{report['range']}（目标 ≤ {report['targetRange']}）",
        f"- 达标：{report['targetMet']}",
        "",
        f"分数序列：{scores}",
    ]
    CONSISTENCY_REPORT.parent.mkdir(parents=True, exist_ok=True)
    CONSISTENCY_REPORT.write_text("\n".join(message) + "\n", "utf-8")
    return {"mode": "consistency", "status": "completed", "scores": scores,
            "report": str(CONSISTENCY_REPORT), **report}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "full", "consistency"], default="smoke")
    parser.add_argument("--case-id", default="too_lenient-01")
    parser.add_argument("--gate", action="store_true", help="full 模式低于 90% 时返回非零")
    args = parser.parse_args()
    settings = Settings()
    if args.mode == "smoke":
        result = asyncio.run(run_smoke())
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result["gatePassed"]:
            sys.exit(1)
        return
    if args.mode == "full":
        result = asyncio.run(run_full(settings, gate=args.gate))
        print(json.dumps({key: value for key, value in result.items() if key != "results"},
                         ensure_ascii=False, indent=2))
        if result["status"] == "not_run":
            return
        if args.gate and not result["gatePassed"]:
            sys.exit(1)
        return
    result = asyncio.run(run_consistency(settings, case_id=args.case_id))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["status"] == "completed" and not result["targetMet"]:
        sys.exit(1)


if __name__ == "__main__":
    main()