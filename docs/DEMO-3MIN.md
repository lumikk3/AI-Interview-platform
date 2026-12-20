# 3 分钟演示脚本（真实状态版）

> 演示前提：Java 后端与 Python 编排已启动；本轮无真实 LLM 凭证，追问/评分走确定性降级，演示重点是链路、工具、恢复和回滚，不把降级结果说成模型效果。

## 0:00–0:20 存量系统仍在

- 打开 Vue 页面（或 `/actuator/health`）与 Java 日志：练习、报告、错题本、计划仍由原 Java 系统提供。
- 说明：本次没有全量重写，迁移的只是 `follow_up` 和 `evaluate` 两个决策节点。

## 0:20–0:40 可回滚开关

```powershell
$env:PRACTICE_ORCHESTRATOR_ENABLED='false'
# 重启后端
```

- 展示 `/actuator/health = UP`。
- 说明：`PythonOrchestratorAdapter` 不注册，请求走原 `SpringAiPracticeFollowUpProvider`；`PythonOrchestratorRollbackTest` 覆盖该边界。

## 0:40–1:05 打开开关，执行一次追问

```powershell
$env:PRACTICE_ORCHESTRATOR_ENABLED='true'
$env:PRACTICE_MCP_ENABLED='true'
$env:PRACTICE_MCP_PROTOCOL='SSE'
$env:PRACTICE_ORCHESTRATOR_URL='http://127.0.0.1:8090'
# 重启后端，再启动 Python（SSE 指向 8088）
```

- 调用 `POST /v1/decisions`（`operation=follow_up`）。
- 展示响应：
  - `degraded=true`（无真实 LLM，确定性追问）；
  - `context` 预算报告；
  - `trace` 含 `supervise / load_context / retrieve / context / followup / emit`。

## 1:05–1:25 展示 LangGraph 节点与执行轨迹

- 打开 [`docs/ORCHESTRATION.md`](ORCHESTRATION.md) 的 Mermaid 图。
- 指出 `thread_id=session_id:turn_no`、checkpoint、trace 的 `step/agent/tool/latencyMs/tokenEstimate/digest`。
- 强调：trace 不保存业务原文，Python 不存会话/报告。

## 1:25–1:45 展示 MCP 工具调用

```powershell
cd orchestration
@'
import asyncio, json
from app.config import Settings
from app.mcp.client import McpTools
async def main():
    async with McpTools(Settings(mcp_transport="sse", mcp_server_url="http://127.0.0.1:8088/sse")) as client:
        print(await client.search_resume_chunks("verify-owner", "resume.pdf", "幂等"))
asyncio.run(main())
'@ | uv run python -
```

- 打开 [`docs/tools.json`](tools.json)，说明三个工具同名同参、类型一致、CI 校验。
- 补充：`run_code_judge` 已用真实 Java Docker 沙箱执行 Python 代码，返回 `passed=1/1`（证据见 `docs/VERIFICATION.md`）。

## 1:45–2:05 模拟 MCP 失败，展示确定性降级

```powershell
$env:PYTHON_MCP_SERVER_URL='http://127.0.0.1:65534/sse'
# 重启 Python（另一个端口 8091 也可，避免打断 8090 的 SSE 会话）
```

- 再发一次 follow_up：HTTP 200，`degraded=true`，`degradationReason` 同时包含 `McpToolError` 与 LLM 未配置。
- 强调：工具失败不阻塞答题主流程，Java 仍是最终业务兜底。

## 2:05–2:25 演示 interrupt/resume

```powershell
# useInterrupt=true 且 answer 为空
POST /v1/decisions  -> interrupted=true
POST /v1/decisions/{thread_id}/resume  {"answer":"..."}
```

- 展示恢复后的 trace 不重复 `load_context/retrieve/followup`。
- 说明 `Command(resume=answer)` 只恢复同一 checkpoint，不是新开一轮。

## 2:25–2:50 30 例评测与 CI 90% 门禁

```powershell
cd orchestration
uv run pytest -q
uv run python evaluate.py --mode smoke
uv run python evaluate.py --mode full
```

- smoke：8/8，`passRate=1.0`，`llmIntegrated=false`。
- full：无凭证 `not_run`；明确说明 30 例结构、三层断言和独立 judge 契约已准备，但不伪造真实模型通过率。
- CI：Java 测试、pytest、契约、smoke 都接入；低于 90% 非零退出。

## 2:50–3:00 关闭开关，证明可以恢复原 Java 链路

- 设 `PRACTICE_ORCHESTRATOR_ENABLED=false`，重启后端，health `UP`。
- 收束句：**可运行、可回滚、有真实 MCP/SSE 与沙箱证据；业务状态仍只有 Java 一份，真实模型评测未联调就不报通过率。**

## 演示前检查

- Java 后端：`/actuator/health=UP`，日志 `Registered tools: 3`。
- Python：`/health=ok`，启动日志 `orchestration graph ready, mcp=sse`。
- 数据库 seed：`verify-owner` 的题库/简历数据存在（可选）。
- 若 Docker Hub 不可达，跳过 Compose 构建，只演示本机 Java + Python（本轮即如此）。
- 不要让第二个独立 SSE client 与 8090 主会话并发；MCP 失败演示用独立端口 8091，避免影响主链路。