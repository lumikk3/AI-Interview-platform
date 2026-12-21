"""trace 聚合：把一次评测/一次线上采样的 trace 变成可读的延迟与降级统计。

输入支持两种行格式（JSONL，每行一条）：

1. `ablation.py` 产出的逐例记录：`{"variant","caseId","wallMs","traceMs","degraded",...}`
2. 编排服务的原始响应：`{"operation","trace":[{"step","latencyMs","tokenEstimate"}],"context":{...},"degraded":false}`

只读文件、只做统计，不产生业务结论。用法：

    python aggregate_trace.py --input reports/ab-baseline.records.jsonl --group-by variant
    python aggregate_trace.py --input traces/online.jsonl --json reports/trace-summary.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent


def _percentile(values: list[float], ratio: float) -> float:
    """最近秩法（nearest-rank）。"""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(1, math.ceil(ratio * len(ordered))) - 1
    return round(ordered[min(index, len(ordered) - 1)], 1)


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 1) if values else 0.0


def normalize(row: dict[str, Any], index: int) -> dict[str, Any]:
    """把两种输入格式归一成同一组字段。"""
    if "trace" in row and isinstance(row.get("trace"), list):
        steps = [item for item in row["trace"] if isinstance(item, dict)]
        context = row.get("context") if isinstance(row.get("context"), dict) else {}
        return {
            "group": row.get("operation") or "service",
            "id": row.get("threadId") or f"row-{index}",
            "wallMs": int(sum(int(item.get("latencyMs") or 0) for item in steps)),
            "traceMs": int(sum(int(item.get("latencyMs") or 0) for item in steps)),
            "degraded": bool(row.get("degraded")),
            "reason": row.get("degradationReason"),
            "promptTokens": int(context.get("promptTokens") or 0),
            "withinBudget": bool(context.get("withinBudget", True)),
            "steps": steps,
            "toolMode": None,
            "passed": None,
            "category": None,
        }
    raw_steps = row.get("steps")
    return {
        "group": str(row.get("variant") or "default"),
        "id": row.get("caseId") or f"row-{index}",
        "wallMs": int(row.get("wallMs") or row.get("traceMs") or 0),
        "traceMs": int(row.get("traceMs") or 0),
        "degraded": bool(row.get("degraded")),
        "reason": row.get("degradationReason"),
        "promptTokens": int(row.get("promptTokens") or 0),
        "withinBudget": bool(row.get("withinBudget", True)),
        "steps": [item for item in raw_steps if isinstance(item, dict)] if isinstance(raw_steps, list) else [],
        "toolMode": row.get("toolMode"),
        "passed": row.get("passed"),
        "category": row.get("category"),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    walls = [row["wallMs"] for row in rows]
    tokens = [row["promptTokens"] for row in rows]
    passed = [row for row in rows if row["passed"] is not None]
    return {
        "n": len(rows),
        "p50Ms": _percentile(walls, 0.5),
        "p95Ms": _percentile(walls, 0.95),
        "maxMs": max(walls) if walls else 0,
        "meanMs": _mean(walls),
        "degradedRate": round(sum(1 for row in rows if row["degraded"]) / len(rows), 4) if rows else 0.0,
        "overBudgetRate": round(sum(1 for row in rows if not row["withinBudget"]) / len(rows), 4) if rows else 0.0,
        "meanPromptTokens": _mean(tokens),
        "maxPromptTokens": max(tokens) if tokens else 0,
        "passRate": round(sum(1 for row in passed if row["passed"]) / len(passed), 4) if passed else None,
        "toolModes": dict(Counter(str(row["toolMode"]) for row in rows if row["toolMode"])),
        "degradeReasons": dict(Counter(str(row["reason"]).split(":")[0] for row in rows if row["degraded"])),
    }


def step_latency(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    buckets: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        for step in row["steps"]:
            buckets[str(step.get("step") or "?")].append(float(step.get("latencyMs") or 0))
    return {
        name: {"n": len(values), "p50Ms": _percentile(values, 0.5),
               "p95Ms": _percentile(values, 0.95), "meanMs": _mean(values)}
        for name, values in sorted(buckets.items())
    }


def _md_table(groups: dict[str, dict[str, Any]]) -> str:
    lines = [
        "| 分组 | n | p50 ms | p95 ms | max ms | 均 token | 最大 token | 降级率 | 超预算率 | 通过率 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, item in groups.items():
        rate = "-" if item["passRate"] is None else f"{item['passRate']:.1%}"
        lines.append(
            f"| `{name}` | {item['n']} | {item['p50Ms']} | {item['p95Ms']} | {item['maxMs']} | "
            f"{item['meanPromptTokens']} | {item['maxPromptTokens']} | "
            f"{item['degradedRate']:.1%} | {item['overBudgetRate']:.1%} | {rate} |"
        )
    return "\n".join(lines)


def _node_md(steps: dict[str, dict[str, float]]) -> str:
    lines = ["| 节点 | n | p50 ms | p95 ms | 均 ms |", "| --- | ---: | ---: | ---: | ---: |"]
    for name, item in steps.items():
        lines.append(f"| `{name}` | {item['n']} | {item['p50Ms']} | {item['p95Ms']} | {item['meanMs']} |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="JSONL 文件")
    parser.add_argument("--group-by", default="group", help="分组字段：group / caseId / category")
    parser.add_argument("--json", default="", help="写出 JSON 结果的路径")
    parser.add_argument("--md", default="", help="写出 Markdown 表格的路径")
    args = parser.parse_args()

    path = Path(args.input)
    if not path.exists():
        print(f"输入不存在: {path}", file=sys.stderr)
        return 2
    rows = [normalize(json.loads(line), index)
            for index, line in enumerate(path.read_text("utf-8").splitlines()) if line.strip()]
    if not rows:
        print("输入为空", file=sys.stderr)
        return 2

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[str(row.get(args.group_by) or row["group"])].append(row)
    summary = {name: summarize(item) for name, item in groups.items()}
    steps = step_latency(rows)
    result = {"input": str(path), "rows": len(rows), "groups": summary, "steps": steps}

    table = _md_table(summary)
    print(table)
    print()
    print("节点级延迟：")
    for name, item in steps.items():
        print(f"  {name:<12} n={item['n']:<4} p50={item['p50Ms']:>8} ms  p95={item['p95Ms']:>8} ms")
    if summary:
        reasons = next(iter(summary.values()))["degradeReasons"]
        if reasons:
            print(f"\n降级原因分布：{reasons}")

    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
        print(f"\nJSON: {args.json}")
    if args.md:
        node_section = (_node_md(steps) if steps else
                        "_本次输入只有逐例汇总（无 trace steps），节点级分解需要编排服务的原始响应。_")
        document = "\n".join([
            "# trace 聚合",
            "",
            f"- 输入：`{path}`",
            f"- 行数：{len(rows)}",
            f"- 分组字段：`{args.group_by}`",
            ("- 说明：`context` 与 `supervise` 两类 trace 与相邻节点共用起始时间，节点耗时存在重叠；"
             "本表只用于相对比较。"),
            "",
            "## 分组",
            "",
            table,
            "",
            "## 节点级延迟",
            "",
            node_section,
            "",
        ])
        Path(args.md).write_text(document, "utf-8")
        print(f"Markdown: {args.md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())