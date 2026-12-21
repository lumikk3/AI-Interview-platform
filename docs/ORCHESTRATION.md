# LangGraph + MCP 灰度架构

## 业务边界

Java 是唯一业务事实源：出题、报告、错题、计划、题库、简历、代码沙箱与持久化仍全部留在 Java。Python 仅承载 `follow_up` 和 `evaluate` 两个本轮决策节点，保存单轮临时图状态与脱敏执行轨迹，不保存业务原文和业务事实。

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
START
  ↓
load_context（Supervisor 路由 + 三层记忆）
  ↓
retrieve（MCP 检索 + 4200 预算裁剪）
  ↓
followup ── operation=evaluate ──→ evaluate
  └────── operation=follow_up ───→ emit
                                      ↑
                                  evaluate
  ↓
emit
  ↓
END
```

- `thread_id = session_id:turn_no`。
- 正常 Java 请求携带完整回答时直接走完图，不触发 `interrupt()`。
- 只有显式 `useInterrupt=true` 且回答为空时，`load_context` 挂起；`POST /v1/decisions/{thread_id}/resume` 以 `Command(resume=answer)` 恢复。
- checkpointer 只保留单轮临时状态与轨迹，完成后清理；幂等依赖同一 checkpoint，不承担业务持久化。
- 默认 `InMemorySaver`；生产可设 `PYTHON_CHECKPOINTER=redis`，`RedisTTLSaver` 按 thread `SETEX`，TTL 默认 3600s（普通 Redis 7/8 可用，不依赖 RedisJSON/RediSearch）。
- 每次请求返回 `context` 报告：`tokens / promptTokens / outputReserve / total / limit / degradedFields / withinBudget`，不返回业务原文。

## Supervisor 与 typed handoff

Supervisor 不是“多 Agent 群聊”，而是规则优先的路由器与结果汇总器：

- 路由只从 `operation` 推导，不调用模型；
- `follow_up → interviewer`，`evaluate → judge`；
- 传给 Worker 的是结构化 payload（`InterviewerPayload` / `JudgePayload`），不是完整聊天记录；
- `max_steps=6` 是真实预算，超限抛 `StepBudgetExceeded`；
- Planner 生产路径仍在 Java，Python 只保留 `PlannerPayload` 契约，不新增公开 `plan` 操作。

## 可回滚开关

`PRACTICE_ORCHESTRATOR_ENABLED=false` 时，Spring 不创建 `PythonOrchestratorAdapter`，仍使用原有 `SpringAiPracticeFollowUpProvider` / `SpringAiEvaluationProvider`。前端 API 不变，因此能按环境或批次灰度、随时回滚。

## 上下文与记忆

- 4200 token 总预算：system 800、JD 400、历史 1200、检索 800、答案 600、输出预留 400。
- 检索、历史、答案按 **检索 → 历史 → 答案** 顺序确定性裁剪；检索结果在 `retrieve` 节点进入预算，不再绕过预算。
- 三层记忆：短期当前原话；中期每 3 轮压缩、每组保留 1 句原话；长期 `weaknessTop3` 由 Java 弱项服务供给，Python 只接收、不落库。

## 工具契约与裁剪

唯一导出契约是 [`docs/tools.json`](tools.json)。Java `@McpTool`、Python MCP client 参数与契约同名、同类型、同 required；CI 校验名称、类型和必填，不再只比名称。

| 工具 | 约束 |
| --- | --- |
| `search_question_bank(ownerId, query, limit)` | 最多 5 条，题干 ≤300 字，每条要点 ≤3 条 |
| `run_code_judge(ownerId, sessionId, questionId, language, source, visibleOnly)` | 唯一有副作用工具；`ModelCallGuard` 租约 + 1.5 秒硬超时；stdout/stderr/compileOutput 裁剪，总回包 ≤4200 字符 |
| `search_resume_chunks(ownerId, resumeName, query, limit)` | owner 隔离，最多 3 段，每段 ≤600 字 |

超时逐层递减：Java 外层上限 5 秒（默认读超时 3.5 秒）→ Python 编排 3.5 秒 → LLM 3 秒 → MCP tool 1.5 秒。MCP 或 LLM 不可用时，图走确定性降级，主流程不因编排依赖无法启动。

## 部署边界

- 本地开发使用 Streamable HTTP 或 SSE；Docker Compose 的 full profile 使用 SSE。
- Python MCP client 支持 stdio，但当前 Java 侧只有 webmvc SSE/Streamable HTTP 依赖，**没有交付 stdio launcher**；文档不再声称“开发环境 stdio 已验证”。
- Spring AI 1.1.8 的 SSE 路径为 `/sse`、消息端点 `/mcp/message`（Streamable HTTP 为 `/mcp`）。
- Java MCP endpoint 只供内部 orchestrator 访问，不向公网暴露；backend 和 orchestrator 端口默认绑定 `127.0.0.1`，nginx 不转发 MCP 路径。
- orchestrator 仅在 full profile 启动并等待 backend healthy，backend 不在启动期反向依赖 orchestrator。

## 评测证据

`orchestration/tests/cases/agent_cases.jsonl` 含 6 类 × 5 例 = 30 例；`smoke_cases.jsonl` 固定 8 例。

- smoke：真实执行确定性图路径 + Schema/规则断言，低于 90% 非零退出。
- full：需要真实生成模型与独立 judge provider；无凭证时明确 `not_run`，不伪造模型通过率。
- consistency：同一回答跑 5 次评分，报告均值/方差/极差；无凭证时 `not_run`。
- 人工抽检：full 生成 3 例 `human-review.jsonl`，默认 `reviewed=false`，不自动置真。