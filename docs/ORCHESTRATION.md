# LangGraph + MCP 灰度架构

## 业务边界

Java 是唯一业务事实源：出题、报告、错题、计划、题库、简历、代码沙箱与持久化仍全部留在 Java。Python 仅承载 `follow_up` 和 `evaluate` 两个本轮决策节点，保存临时图状态与执行轨迹，不保存业务原文和业务事实。

```mermaid
flowchart LR
  Vue["Vue 前端（无需改造）"] --> Java["Java Spring AI 主流程"]
  Java -->|内部 HTTP /v1/decisions| Python["Python LangGraph 编排"]
  Python -->|MCP client| Mcp["Java MCP Server"]
  Mcp -->|题库 / 简历 / 沙箱| Data["Java 业务数据与持久化"]
  Java -->|出题 / 报告 / 错题 / 计划| Data
```

MCP server 固定在 Java；Python 不反向提供 MCP server，也不复制一套题库或报告数据库。

## 图与恢复

```text
load_context → retrieve → followup →(条件) evaluate → emit
```

- `thread_id = session_id:turn_no`。
- 正常 Java 请求携带完整回答时直接走完图，不触发 `interrupt()`。
- 只有显式 `useInterrupt=true` 且回答为空时，`load_context` 挂起；`POST /v1/decisions/{thread_id}/resume` 以 `Command(resume=answer)` 恢复。
- checkpointer 只保留单轮临时状态与轨迹，完成后清理；幂等依赖同一 checkpoint，不承担业务持久化。

## 可回滚开关

`PRACTICE_ORCHESTRATOR_ENABLED=false` 时，Spring 不创建 `PythonOrchestratorAdapter`，仍使用原有 `SpringAiPracticeFollowUpProvider` / `SpringAiEvaluationProvider`。前端 API 不变，因此能按环境或批次灰度、随时回滚。

## 工具契约与裁剪

唯一导出契约是 [`docs/tools.json`](tools.json)。Java `@McpTool`、Python MCP client 参数与契约同名同参，统一 camelCase。

| 工具 | 约束 |
| --- | --- |
| `search_question_bank(ownerId, query, limit)` | 最多 5 条，题干 ≤300 字，每条要点 ≤3 条 |
| `run_code_judge(ownerId, sessionId, questionId, language, source, visibleOnly)` | 唯一有副作用工具；`ModelCallGuard` 租约 + 1.5 秒硬超时 |
| `search_resume_chunks(ownerId, resumeName, query, limit)` | owner 隔离，最多 3 段，每段 ≤600 字 |

超时逐层递减：Java 外层上限 5 秒（默认读超时 3.5 秒）→ Python 编排 3.5 秒 → LLM 3 秒 → MCP tool 1.5 秒。MCP 或 LLM 不可用时，图走确定性降级，主流程不因编排依赖无法启动。

## 部署边界

开发可使用 stdio；Docker Compose 的 full profile 使用 SSE。Spring AI 1.1.8 的默认路径是 SSE `/sse`、消息端点 `/mcp/message`（Streamable HTTP 为 `/mcp`）。Java MCP endpoint 只供容器内 orchestrator 访问，不向公网暴露；当前 backend 和 orchestrator 端口默认绑定 `127.0.0.1`，`web/nginx.conf` 仅转发 `/api/`、`/ws/`、登录接口和 `/actuator/health`，不转发 MCP 路径。orchestrator 仅在 full profile 启动并等待 backend healthy，backend 不在启动期反向依赖 orchestrator。

## 评测证据

`orchestration/tests/cases/agent_cases.jsonl` 含 6 类 × 5 例 = 30 例；`smoke_cases.jsonl` 固定 8 例。smoke 真实执行确定性图路径并做 Schema + 规则断言，低于 90% 非零退出。当前 full 模式尚未接入独立 judge provider，因此始终明确输出 `not_run`，只生成报告骨架，不伪造模型通过率。
