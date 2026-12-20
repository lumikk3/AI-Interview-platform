# 2 分钟演示脚本（历史版本）

> 当前演示以 [DEMO-3MIN.md](DEMO-3MIN.md) 为准；本文件保留早期 2 分钟版本。

## 0:00–0:20 存量系统仍在

打开 Java 应用与 Vue 页面，展示练习、报告、错题本仍由原 Java 系统提供。说明：这次没有全量重写，迁移的只是 `follow_up` 和 `evaluate` 两个决策节点。

## 0:20–0:40 可回滚开关

展示 `PRACTICE_ORCHESTRATOR_ENABLED=false`，说明请求仍走原 `SpringAiPracticeFollowUpProvider`。打开为 `true` 后才进入 Python LangGraph，前端无需改动。

## 0:40–1:00 调用链

打开 [`ORCHESTRATION.md`](ORCHESTRATION.md) 的 Mermaid 图，按顺序讲：

`Vue → Java → 内部 HTTP → Python LangGraph → MCP client → Java MCP server`

强调业务数据仍在 Java，Python 仅保存本轮临时状态和 trace。

## 1:00–1:25 interrupt / resume

发起一个 `useInterrupt=true` 且回答为空的请求，展示响应 `interrupted: true`；再调用：

`POST /v1/decisions/{thread_id}/resume`

传入 answer，展示同一 `thread_id` 从 checkpoint 恢复，已完成节点不重复执行。正常携带完整回答的请求不会中断。

## 1:25–1:45 工具与裁剪

打开 [`docs/tools.json`](tools.json)，展示三个 tool 的名称和 camelCase 参数。说明题库最多 5 条/题干 300 字/要点 3 条；简历最多 3 段/每段 600 字；代码判题是唯一副作用工具，有租约和 1.5 秒硬超时。

## 1:45–2:00 评测证据与结束语

运行：

```bash
cd orchestration
uv run pytest -q
uv run python evaluate.py --mode smoke
```

展示固定 8 例 smoke 的 Schema + 规则通过率和 90% 门禁；说明 full 需独立 judge provider，未配置即 `not_run`。收束为一句话：**可运行、可回滚、有评测证据，业务状态仍只有 Java 一份。**

## 演示前检查