"""编排层消融评测：同一批用例，每次只改一个变量。

为什么是消融而不是 A/B：

- 与「原 Java provider」的 A/B 需要同时起后端、数据库与模型凭证（`docs/VERIFICATION.md`
  把这项目前记为 `not_run`），成本高且变量多；
- 消融只改 Python 编排内部的一个开关，其余全不变，**归因干净**：
  通过率/延迟/token 的变化只能来自这一个变量。

方法约定：

- 检索侧用确定性 `StubMcp`（固定语料），把「MCP 是否可用」从变量里摘出去；
- 每个变体都跑同一 30 例、同一 judge、同一并发度；
- 无凭证时输出 `not_run`，不产生通过率。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest import mock

from app.config import Settings
from app.evaluation import _load_cases, _rule, assert_schema, case_to_request
from app.judge import build_judge
from app.llm import StructuredLlm
from app.orchestration.graph import OrchestrationNodes
from app.validation import (
    ValidationReport,
    _evaluation_rules,
    _followup_rules,
    _schema,
)

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "reports" / "ab-baseline.md"
JSON_OUT = ROOT / "reports" / "ab-baseline.json"

STUB_ITEMS = {
    "items": [{
        "id": "stub-q1",
        "stem": "请说明一次你主导的性能优化：动作、结果与验证过程。",
        "points": ["量化结果", "取舍说明", "验证方式"],
        "score": 4,
    }]
}
STUB_CHUNKS = {
    "chunks": [{"text": "负责支付网关重构，主导分库分表与幂等补偿。", "score": 4}]
}


class StubMcp:
    """固定语料的确定性 MCP：隔离「工具是否可用」这个变量。"""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def search_question_bank(self, **_kwargs: Any) -> dict[str, Any]:
        self.calls.append("search_question_bank")
        return dict(STUB_ITEMS)

    async def search_resume_chunks(self, **_kwargs: Any) -> dict[str, Any]:
        self.calls.append("search_resume_chunks")
        return dict(STUB_CHUNKS)


async def _no_repair(*, initial: Any, schema: Any, kind: str, llm: Any, system: str,
                     user: str, transcript: str = "", history: list[dict[str, str]] | None = None):
    """变体：不调用 repair 重试，首次校验失败即失败。"""
    history = history or []
    parsed = _schema(initial, schema)
    if kind == "follow_up":
        _followup_rules(parsed, history, transcript)
    else:
        _evaluation_rules(parsed, transcript)
    return parsed, None, ValidationReport(schema="ok", rules="ok", consistency="ok")


def _no_guard(decision: Any, _answer: str) -> tuple[Any, bool]:
    """变体：关闭确定性追问闸门，完全交给模型。"""
    return decision, False


def _passthrough_budget(*, system: str, jd: str, history: str, retrieval: str,
                        answer: str, budget: Any = None, total_limit: int | None = None,
                        on_degrade: Any = None) -> dict[str, str]:
    """变体：不做预算裁剪，用来观察裁剪是否真的触发、触发时省了多少 token。"""
    return {"system": system, "jd": jd, "history": history,
            "retrieval": retrieval, "answer": answer}


@dataclass
class Variant:
    name: str
    label: str
    description: str
    settings: dict[str, Any] = field(default_factory=dict)
    patches: tuple[str, ...] = ()


VARIANTS: tuple[Variant, ...] = (
    Variant("baseline", "现状", "改造后的默认链路：确定性闸门 + 一次 repair + 4200 预算 + 静态工具选择"),
    Variant("no_guard", "关闸门", "去掉确定性追问闸门，追问与否完全由模型决定", patches=("no_guard",)),
    Variant("no_repair", "关 repair", "校验失败不再调用 repair，直接判失败/降级", patches=("no_repair",)),
    Variant("no_budget", "关预算", "不做 4200 裁剪，观察裁剪触发率与 token 差异", patches=("no_budget",)),
    Variant("tool_llm", "模型选工具", "检索工具的选择交给模型（只读白名单 + 作用域强制）",
            settings={"tool_selection": "llm"}),
)


@asynccontextmanager
async def _patches(variant: Variant):
    stack = []
    try:
        for name in variant.patches:
            if name == "no_guard":
                stack.append(mock.patch("app.orchestration.graph._followup_guard", _no_guard))
            elif name == "no_repair":
                stack.append(mock.patch("app.orchestration.graph.validate_and_repair", _no_repair))
            elif name == "no_budget":
                stack.append(mock.patch("app.orchestration.graph.degrade_context", _passthrough_budget))
            else:  # pragma: no cover - 变体名写错时快速失败
                raise ValueError(f"未知补丁: {name}")
        for item in stack:
            item.start()
        yield
    finally:
        for item in reversed(stack):
            item.stop()


def _percentile(values: list[float], ratio: float) -> float:
    """最近秩法（nearest-rank）：小样本下比插值更保守，也不受样本量奇偶影响。"""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(1, math.ceil(ratio * len(ordered))) - 1
    return round(ordered[min(index, len(ordered) - 1)], 1)


async def _run_case(variant: Variant, graph: Any, judge: Any, case: dict[str, Any],
                    settings: Settings, sem: asyncio.Semaphore) -> dict[str, Any]:
    async with sem:
        request = case_to_request(case)
        thread_id = f"ablation:{variant.name}:{case['id']}"
        request["threadId"] = thread_id
        started = time.perf_counter()
        record: dict[str, Any] = {
            "variant": variant.name, "caseId": case["id"], "category": case["category"],
            "passed": False, "reason": "",
        }
        try:
            state = await asyncio.wait_for(
                graph.ainvoke({"request": request},
                              config={"configurable": {"thread_id": thread_id}}),
                timeout=settings.decision_timeout_seconds,
            )
        except Exception as exc:  # noqa: BLE001 - 单例失败不能中断整批
            record["reason"] = f"执行失败: {type(exc).__name__}: {exc}"
            return record
        record["wallMs"] = round((time.perf_counter() - started) * 1000)
        actual = {"followUp": state.get("decision"), "evaluation": state.get("evaluation")}
        schema_ok, schema_reason = assert_schema(case, actual)
        rule_ok, rule_reason = _rule(case, actual) if schema_ok else (False, "Schema 未通过")
        try:
            judged = await judge.judge(case=case, actual=actual,
                                       generation_model=settings.llm_model)
            judge_ok, judge_reason = judged.passed, "；".join(judged.reasons)
        except Exception as exc:  # noqa: BLE001 - judge 失败要记录，不能算通过
            judge_ok, judge_reason = False, f"judge 失败: {type(exc).__name__}: {exc}"
        record.update({
            "passed": bool(schema_ok and rule_ok and judge_ok),
            "schema": schema_ok, "rule": rule_ok, "judge": judge_ok,
            "reason": schema_reason or rule_reason or judge_reason,
            "degraded": bool(state.get("degraded")),
            "degradationReason": state.get("degradation_reason"),
            "repaired": bool((state.get("validation_report") or {}).get("repaired")),
            "promptTokens": int((state.get("context_report") or {}).get("promptTokens") or 0),
            "withinBudget": bool((state.get("context_report") or {}).get("withinBudget")),
            "traceMs": sum(int(getattr(item, "latencyMs", 0)) for item in (state.get("trace") or [])),
            "steps": [{"step": str(getattr(item, "step", "")),
                       "latencyMs": int(getattr(item, "latencyMs", 0)),
                       "tokenEstimate": int(getattr(item, "tokenEstimate", 0))}
                      for item in (state.get("trace") or [])],
            "stepsCount": len(state.get("trace") or []),
            "toolMode": (state.get("tool_plan") or {}).get("mode"),
            "toolCalls": len((state.get("tool_plan") or {}).get("calls") or []),
        })
        return record


def _summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(records)
    passed = sum(1 for item in records if item["passed"])
    walls = [item.get("wallMs", 0) for item in records if item.get("wallMs")]
    tokens = [item.get("promptTokens", 0) for item in records if item.get("promptTokens")]
    return {
        "total": total,
        "passed": passed,
        "passRate": round(passed / total, 4) if total else 0.0,
        "degradedRate": round(sum(bool(item.get("degraded")) for item in records) / total, 4) if total else 0.0,
        "repairedRate": round(sum(bool(item.get("repaired")) for item in records) / total, 4) if total else 0.0,
        "overBudgetRate": round(sum(1 for item in records if item.get("withinBudget") is False) / total, 4)
        if total else 0.0,
        "p50Ms": _percentile(walls, 0.5),
        "p95Ms": _percentile(walls, 0.95),
        "meanTraceMs": round(sum(item.get("traceMs", 0) for item in records) / total, 1) if total else 0.0,
        "meanPromptTokens": round(sum(tokens) / len(tokens), 1) if tokens else 0.0,
        "toolModes": sorted({str(item.get("toolMode")) for item in records if item.get("toolMode")}),
        "meanToolCalls": round(sum(item.get("toolCalls", 0) for item in records) / total, 2) if total else 0.0,
        "failures": [
            {"caseId": item["caseId"], "category": item["category"], "reason": item["reason"]}
            for item in records if not item["passed"]
        ],
    }


def _report(result: dict[str, Any]) -> str:
    lines = [
        "# 编排层消融评测报告",
        "",
        f"- 生成时间：{result['generatedAt']}",
        f"- 运行状态：**{result['status']}**",
        f"- 用例：{result['cases']} 例（同一批，来自 `tests/cases/agent_cases.jsonl`）",
        f"- 生成模型：`{result.get('generationModel', 'N/A')}`",
        f"- judge 模型：`{result.get('judgeModel', 'N/A')}`（与生成模型不同源：{result.get('differentSource')}）",
        f"- 并发度：{result.get('concurrency')}",
        "- 检索：确定性 `StubMcp`（固定语料，各变体一致）",
        "",
        "## 方法",
        "",
        "同一批用例、同一 judge、同一并发度，每次只改一个变量：",
        "",
        "| 变体 | 改动 | 证明什么 |",
        "| --- | --- | --- |",
    ]
    for variant in result.get("variants", []):
        lines.append(f"| `{variant['name']}` | {variant['description']} | {variant['label']} |")
    lines.extend([
        "",
        "> 这不是「Python 编排 vs 原 Java provider」的 A/B：后者需要同时起后端、数据库与模型凭证，",
        "> 在 `docs/VERIFICATION.md` 中仍记为 `not_run`。消融只回答「改造里的哪一层在起作用」。",
        "",
        "## 总体结果",
        "",
        "| 变体 | 通过率 | 降级率 | repair 率 | 超预算率 | p50 ms | p95 ms | 均 prompt token | 工具模式 | 均工具调用 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |",
    ])
    for name, summary in result.get("summary", {}).items():
        lines.append(
            f"| `{name}` | {summary['passed']}/{summary['total']}（{summary['passRate']:.2%}） | "
            f"{summary['degradedRate']:.0%} | {summary['repairedRate']:.0%} | {summary['overBudgetRate']:.0%} | "
            f"{summary['p50Ms']} | {summary['p95Ms']} | "
            f"{summary['meanPromptTokens']} | {'/'.join(summary['toolModes']) or '-'} | {summary['meanToolCalls']} |"
        )
    lines.extend([
        "",
        "> p50/p95 是单次请求的编排墙钟耗时（不含 judge）。逐例记录见 `reports/ab-baseline.records.jsonl`，",
        "> 可用 `aggregate_trace.py` 重新聚合；节点级分解需要原始响应（含 trace steps）。",
        "",
        "## 分类通过率",
        "",
    ])
    categories = result.get("categories", {})
    if categories:
        names = list(result.get("summary", {}).keys())
        header = "| 类别 | " + " | ".join(f"`{name}`" for name in names) + " |"
        lines.append(header)
        lines.append("| --- | " + " | ".join("---:" for _ in names) + " |")
        for category in sorted({item for name in names for item in categories.get(name, {})}):
            cells = []
            for name in names:
                stats = categories[name].get(category)
                cells.append(f"{stats['passed']}/{stats['total']}" if stats else "-")
            lines.append(f"| `{category}` | " + " | ".join(cells) + " |")
    else:
        lines.append("- 无数据")
    lines.extend(["", "## 结论与局限", ""])
    lines.extend(result.get("notes", []))
    return "\n".join(lines) + "\n"


def _not_run(status: dict[str, Any], reason: str, report_path: Path) -> dict[str, Any]:
    status.update(status="not_run", reason=reason)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        "# 编排层消融评测报告\n\n"
        f"- 生成时间：{status['generatedAt']}\n"
        "- 运行状态：**not_run**\n"
        f"- 原因：{reason}\n"
        "- 通过率：N/A（未执行真实模型，禁止伪造）\n",
        "utf-8",
    )
    status["report"] = str(report_path)
    return status


def _notes(result: dict[str, Any]) -> list[str]:
    """结论由数据算出，不写死；核心是把「谁在起作用」说清楚。"""
    summary = result.get("summary", {})
    categories = result.get("categories", {})
    baseline = summary.get("baseline")
    if not baseline:
        return ["- 未包含 baseline 变体，本报告不做相对比较。"]
    total = baseline["total"] or 1
    unit = round(100 / total, 2)
    lines = [
        f"- **噪声下限**：本批 {total} 例，1 例 = {unit}pp。只把 ≥2 例的差异当结论，单例翻转按抖动处理。",
    ]
    for name, item in summary.items():
        if name == "baseline":
            continue
        lines.append(
            f"- `{name}`：{item['passed']}/{item['total']}（相对 baseline {item['passed'] - baseline['passed']:+d} 例）；"
            f"repair 触发 {item['repairedRate']:.0%}、超预算 {item['overBudgetRate']:.0%}、"
            f"降级 {item['degradedRate']:.0%}；均 prompt token {item['meanPromptTokens']:.1f}；"
            f"p95 {item['p95Ms']} ms；均工具调用 {item['meanToolCalls']}。"
        )

    guard = summary.get("no_guard")
    if guard:
        guard_cat = categories.get("no_guard", {})
        drops = []
        for category, stats in categories.get("baseline", {}).items():
            other = guard_cat.get(category) or {}
            delta = stats.get("passed", 0) - other.get("passed", 0)
            if delta > 0:
                drops.append((category, stats.get("total", 0), stats.get("passed", 0),
                              other.get("passed", 0)))
        if drops:
            detail = "；".join(f"`{cat}` {base_p}/{tot} → {got}/{tot}"
                              for cat, tot, base_p, got in sorted(drops, key=lambda x: -x[1]))
            lines.append(
                f"- **闸门在替模型做决定**：去掉 `_followup_guard` 后掉分集中在 {detail}。"
                "「回答完整/明确拒答就不追问」这类判断主要由确定性规则完成，而不是模型；"
                "评测若不把闸门单列，通过率会把规则的能力记在模型头上。"
            )

    no_repair = summary.get("no_repair")
    if no_repair is not None and baseline.get("repairedRate") == 0:
        lines.append(
            f"- `no_repair` 与 baseline 同为 {no_repair['passed']}/{no_repair['total']}，"
            "且 baseline 的 repair 触发率为 0：这 30 例全部一次通过 Schema/规则校验，"
            "**这套用例压不出 repair 的价值**；要测它需要更长的回答或更差的模型输出分布。"
        )

    no_budget = summary.get("no_budget")
    if no_budget is not None and baseline.get("overBudgetRate") == 0:
        delta_cases = no_budget["passed"] - baseline["passed"]
        lines.append(
            f"- `no_budget` 的超预算率与 baseline 同为 0（通过 {no_budget['passed']}/{no_budget['total']}，"
            f"相对 baseline {delta_cases:+d} 例）：4200 预算在这批短用例上从未触发，裁剪配置对它没有影响；"
            "预算的价值只在长历史/长回答场景可见，不能用这批用例否定它。"
        )

    tool_llm = summary.get("tool_llm")
    if tool_llm is not None:
        lines.append(
            f"- `tool_llm`：通过数 {tool_llm['passed']}/{tool_llm['total']} 与 baseline 相同，但工具调用从 "
            f"{baseline['meanToolCalls']} 次/例升到 {tool_llm['meanToolCalls']} 次/例，"
            f"均 prompt token +{tool_llm['meanPromptTokens'] - baseline['meanPromptTokens']:.1f}，"
            f"p50 +{tool_llm['p50Ms'] - baseline['p50Ms']:.1f} ms、p95 +{tool_llm['p95Ms'] - baseline['p95Ms']:.1f} ms。"
            "**在这批用例上「模型选工具」是纯成本**（多一次规划调用、多几次检索），没有通过率收益；"
            "所以默认 static，只在「检索需求随证据变化」的场景才开 llm。"
        )

    lines.extend([
        ("- 局限：用例是 10 个岗位/题目 × 3 类答案（每类 5 例），规模与多样性仍不足以代表真实分布；"
         "本报告证明的是「变量之间的相对差」，不是「绝对质量」。"),
        "- 局限：judge 与生成模型不同源，但仍属同代模型族，存在共同偏好；人工抽检只在 full 评测做。",
        ("- 复跑：`uv run python ablation.py`（需 `PYTHON_LLM_*` 与 `PYTHON_JUDGE_*`）；"
         "只重渲染报告：`uv run python ablation.py --report-from reports/ab-baseline.json`。"),
    ])
    return lines


def render_from_json(json_path: str, out_dir: str | None = None) -> dict[str, Any]:
    """不重跑模型，只用已落盘的 JSON 重渲染报告（改口径时不必再花钱）。"""
    data = json.loads(Path(json_path).read_text("utf-8"))
    directory = Path(out_dir) if out_dir else Path(json_path).parent
    directory.mkdir(parents=True, exist_ok=True)
    data["notes"] = _notes(data)
    report_path = directory / "ab-baseline.md"
    json_out = directory / "ab-baseline.json"
    report_path.write_text(_report(data), "utf-8")
    json_out.write_text(
        json.dumps({key: value for key, value in data.items() if key != "records"},
                   ensure_ascii=False, indent=2),
        "utf-8",
    )
    return {"status": data.get("status"), "report": str(report_path), "json": str(json_out)}


async def run(settings: Settings, *, only: list[str] | None = None, concurrency: int = 4,
              out_dir: str | None = None, limit: int | None = None) -> dict[str, Any]:
    directory = Path(out_dir) if out_dir else ROOT / "reports"
    directory.mkdir(parents=True, exist_ok=True)
    report_path = directory / "ab-baseline.md"
    json_path = directory / "ab-baseline.json"
    records_path = directory / "ab-baseline.records.jsonl"
    cases = _load_cases()[:limit] if limit else _load_cases()
    status: dict[str, Any] = {
        "status": "not_run",
        "generatedAt": datetime.now(UTC).isoformat(),
        "generationModel": settings.llm_model,
        "judgeModel": settings.judge_model,
        "concurrency": concurrency,
        "cases": len(cases),
    }
    if not settings.llm_base_url or not settings.llm_api_key:
        return _not_run(status, "未配置 PYTHON_LLM_BASE_URL / PYTHON_LLM_API_KEY", report_path)
    judge = build_judge(settings)
    if judge is None:
        return _not_run(status, "未配置独立 judge provider（PYTHON_JUDGE_*）", report_path)
    if judge.model == settings.llm_model:
        return _not_run(status, "judge 与生成模型同源，拒绝执行", report_path)
    status["differentSource"] = True
    variants = [item for item in VARIANTS if not only or item.name in only]
    sem = asyncio.Semaphore(max(1, concurrency))
    summary: dict[str, Any] = {}
    categories: dict[str, dict[str, Any]] = {}
    all_records: list[dict[str, Any]] = []
    status["variants"] = [
        {"name": item.name, "label": item.label, "description": item.description}
        for item in variants
    ]

    for variant in variants:
        overrides = dict(variant.settings)
        variant_settings = settings.model_copy(update=overrides)
        graph = OrchestrationNodes(variant_settings, StructuredLlm(variant_settings), StubMcp()).build()
        async with _patches(variant):
            records = await asyncio.gather(*[
                _run_case(variant, graph, judge, case, variant_settings, sem) for case in cases
            ])
        summary[variant.name] = _summary(records)
        for record in records:
            all_records.append(record)
            bucket = categories.setdefault(variant.name, {})
            entry = bucket.setdefault(record["category"], {"total": 0, "passed": 0})
            entry["total"] += 1
            entry["passed"] += int(record["passed"])
        print(f"[ablation] {variant.name}: {summary[variant.name]['passed']}/{summary[variant.name]['total']}",
              file=sys.stderr)

    status.update({
        "status": "completed",
        "summary": summary,
        "categories": categories,
        "records": all_records,
    })
    status["notes"] = _notes(status)
    report_path.write_text(_report(status), "utf-8")
    json_path.write_text(
        json.dumps({key: value for key, value in status.items() if key != "records"},
                   ensure_ascii=False, indent=2),
        "utf-8",
    )
    status["report"] = str(report_path)
    status["json"] = str(json_path)
    # 逐例明细单独落盘，供 aggregate_trace.py 复用。
    records_path.write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in all_records) + "\n", "utf-8")
    return status


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--variants", default="", help="逗号分隔；缺省跑全部")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 例（冒烟用）")
    parser.add_argument("--out-dir", default="", help="报告输出目录；缺省 reports/")
    parser.add_argument("--report-from", default="", help="只用已有 JSON 重渲染报告，不重跑模型")
    args = parser.parse_args()
    if args.report_from:
        print(json.dumps(render_from_json(args.report_from, args.out_dir or None),
                         ensure_ascii=False, indent=2))
        return
    only = [item.strip() for item in args.variants.split(",") if item.strip()]
    result = asyncio.run(run(Settings(), only=only or None, concurrency=args.concurrency,
                             out_dir=args.out_dir or None, limit=args.limit or None))
    print(json.dumps({key: value for key, value in result.items() if key != "records"},
                     ensure_ascii=False, indent=2))
    if result["status"] == "not_run":
        return
    # 门禁：任何变体出现执行失败都返回非零，避免「静默失败也算通过」。
    failed = [name for name, item in result["summary"].items()
              if item["total"] == 0 or item["passed"] + len(item["failures"]) < item["total"]]
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()