"""Agent 行为评测 CLI：smoke 固定 8 例，full 输出未联调 Markdown 报告。"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from app.evaluation import _load_cases, run_smoke

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "reports" / "full-report.md"


def _full_report() -> str:
    cases = _load_cases()
    previous = REPORT.read_text("utf-8") if REPORT.exists() else None
    comparison = "首次运行，无历史报告" if previous is None else "上次报告存在；本次未联调，不比较模型指标"
    consistency_note = "未执行；真实一致性必须来自同一回答的 5 次独立推理"
    lines = [
        "# Agent 行为评测报告",
        "",
        f"- 生成时间：{datetime.now(timezone.utc).isoformat()}",
        "- 运行状态：**not_run**",
        "- 原因：未配置与生成模型不同源的独立 judge provider",
        "- 通过率：N/A（未执行真实 LLM，禁止伪造）",
        f"- 用例总数：{len(cases)}（6 类 × 5 例）",
        "",
        "## 分类覆盖",
        "",
        "| 类别 | 用例数 | 执行状态 |",
        "| --- | ---: | --- |",
    ]
    categories = ["should_followup", "should_not_followup", "off_topic",
                  "out_of_scope", "too_strict", "too_lenient"]
    for category in categories:
        lines.append(f"| `{category}` | {sum(c['category'] == category for c in cases)} | not_run |")
    lines.extend([
        "",
        "## 三层断言设计",
        "",
        "1. Schema：Pydantic/JSON Schema 校验，O(1)。",
        "2. 规则表达式：引用原文、不重复历史、类别边界等确定性断言。",
        "3. LLM-as-judge：独立 provider、温度 0、两次取中位、10% 人工抽检（当前未联调）。",
        "",
        "## Top5 失败案例",
        "",
        "未联调，暂不生成失败案例。",
        "",
        "## 评分一致性",
        "",
        f"- 一致性：{consistency_note}",
        "",
        "## 与上次对比",
        "",
        comparison,
        "",
        "> 本报告只记录真实执行状态；未配置模型凭证时不会把 fixture 结构校验冒充为模型通过率。",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["smoke", "full"], default="smoke")
    args = parser.parse_args()
    if args.mode == "smoke":
        result = asyncio.run(run_smoke())
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result["gatePassed"]:
            sys.exit(1)
        return
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(_full_report(), "utf-8")
    print(json.dumps({"mode": "full", "status": "not_run", "report": str(REPORT),
                      "reason": "需要配置独立 judge provider"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
