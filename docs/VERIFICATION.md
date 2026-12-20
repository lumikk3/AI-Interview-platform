# 验证记录（2026-12-21）

> 本文件只记录本轮实际执行的命令与结果。未执行项明确写 `not_run`，不以“应该通过”代替。

## 环境

| 项 | 值 |
| --- | --- |
| OS | Windows |
| JDK | 21.0.11（`D:\Program Files\Java\jdk-21.0.11`） |
| Python | 3.12（uv 0.8.15） |
| Docker | 28.4.0 / Compose v2.39.4（Docker Desktop） |
| 数据库 | 临时 pgvector `pgvector/pgvector:pg16`，`127.0.0.1:55432/interview` |
| Redis | 本机 `127.0.0.1:6379` |
| 模型 | `deepseek-v4.1-flash`（生成）+ `mimo-v2.6-flash`（judge，独立 provider） |
| 分支 | `codex/python-langgraph-mcp` |

## 1. 自动化测试

| 命令 | 结果 |
| --- | --- |
| `.\mvnw.cmd -pl consumer -am test` | **387 tests, 0 failures, 0 errors, 20 skipped；BUILD SUCCESS**（23.8s） |
| `uv run pytest -q` | **59 passed, 1 warning**（LangGraph 依赖的 pending deprecation warning） |
| `uv run ruff check app tests evaluate.py verify_tools_contract.py` | **All checks passed** |
| `uv run python verify_tools_contract.py` | **status=ok**，校验名称、参数类型、required |
| `uv run python evaluate.py --mode smoke` | **8/8, passRate=1.0, gatePassed=true, llmIntegrated=false**，exit 0 |
| `docker compose config --quiet` | 通过 |
| `docker compose --profile full config --quiet` | 通过 |

## 2. Java 启动与 MCP 注册

本机运行 Spring Boot jar，连接临时 pgvector 数据库：

- Flyway：**22 migrations**，版本到 v22；
- `/actuator/health`：**UP**；
- MCP server 日志：**`Registered tools: 3`**；
- MCP 协议：SSE，`/sse` + `/mcp/message`；
- 使用显式占位 `Ali_API_KEY=dummy-for-startup` 完成 Bean 创建，仅用于启动/握手验证，不是真实模型凭证。

## 3. Python → Java SSE MCP

Python 编排服务使用持久 SSE 会话连接 `http://127.0.0.1:8088/sse`，启动日志：

```text
orchestration graph ready, mcp=sse
```

带 seed 数据的真实调用：

- follow_up（`resumeName=resume.pdf`）触发 `search_resume_chunks`；
- evaluate 触发 `search_question_bank`；
- 两次 HTTP 均 200，trace 的 `retrieve` 节点 `tool=mcp`；
- `context.tokens.retrieval` 分别为 **60 / 66**，证明检索结果进入预算。

证据：[`java-mcp-sse.json`](evidence/java-mcp-sse.json)、[`final-follow.json`](evidence/final-follow.json)、[`final-evaluate.json`](evidence/final-evaluate.json)。

## 4. run_code_judge 真实判题

通过 Python MCP client 调用 Java `run_code_judge`，Java 侧创建 Docker 沙箱：

| 用例 | 输入 | 结果 |
| --- | --- | --- |
| 选择题 | 选中 `A` | `status=passed, passedCases=1/1` |
| Python 编程题 | `print(input())`，stdin=`hello` | `status=passed, passedCases=1/1, runtimeMs=696, stdout=hello` |

证据：[`run-code-judge.json`](evidence/run-code-judge.json)、[`run-code-judge-coding.json`](evidence/run-code-judge-coding.json)。

## 5. interrupt / resume

- `useInterrupt=true` 且 answer 为空：HTTP 200，`interrupted=true`，trace 只有 `interrupt`；
- `POST /v1/decisions/{thread_id}/resume` 传入 answer：HTTP 200，`interrupted=false`；
- 恢复后 trace 为 `supervise / load_context / retrieve / context / followup / emit`，已完成节点没有重复执行。

证据：[`interrupt-resume.json`](evidence/interrupt-resume.json)。

## 6. MCP 不可用降级

将 Python 指向不可达 MCP（`127.0.0.1:65534`）后：

- Python 图仍启动（初始化 1.5s 超时后降级）；
- follow_up HTTP 200，`degraded=true`；
- `degradationReason` 同时包含 `McpToolError` 与 `Python LLM 未配置`，不会只保留最后一个原因。

证据：[`mcp-unavailable.json`](evidence/mcp-unavailable.json)。

## 7. 可回滚开关

- `PRACTICE_ORCHESTRATOR_ENABLED=false` 启动 Java，`/actuator/health=UP`；
- `PythonOrchestratorRollbackTest` 通过，验证 `PythonOrchestratorAdapter` 不注册；
- 前端接口不变，无需回滚数据库。

证据：[`rollback.json`](evidence/rollback.json)。

## 8. Docker / 全容器链路

- Compose 配置解析通过；
- **镜像构建未完成**：`docker compose --profile full up -d --build` 在拉取 `eclipse-temurin:21-jdk-alpine`、`node:22-alpine`、`nginx:alpine` 时失败，原因是当前网络访问 Docker Hub 超时/无法获取 token。
- 因此本轮不使用“Vue → Java → Python → MCP 全容器链路已通过”的表述；已用本机 Java + Python + 真实 SSE MCP + 真实 Docker 沙箱替代验证核心链路。

## 9. 真实模型评测结果（已执行）

2026-12-21 本轮使用用户提供的真实凭证执行：

- 生成模型：`deepseek-v4.1-flash`
- judge：`mimo-v2.6-flash`（独立 provider，非同名模型）
- 命令：

```powershell
$env:PYTHON_LLM_TIMEOUT_SECONDS='60'
$env:PYTHON_JUDGE_TIMEOUT_SECONDS='60'
$env:PYTHON_DECISION_TIMEOUT_SECONDS='180'
uv run python evaluate.py --mode full --gate
```

结果：

| 指标 | 值 |
| --- | ---: |
| 总用例 | 30 |
| 通过 | 16 |
| 通过率 | 0.5333 |
| 90% 门禁 | **False（exit 1）** |
| 报告 | `reports/full-report.md` |

分类：`should_followup 5/5`、`should_not_followup 0/5`、`off_topic 5/5`、`out_of_scope 3/5`、`too_strict 0/5`、`too_lenient 3/5`。

一致性：

```powershell
uv run python evaluate.py --mode consistency --case-id too_lenient-01
```

```text
scores = [55, 65, 67, 67, 64]
mean = 63.6
variance = 19.84   (目标 <=0.3)
range = 12.0       (目标 <=1)
targetMet = false
```

失败不是“没联调”，而是真实的模型/用例问题：

- `should_followup` 与 `should_not_followup` 的答案都含动作和结果，区分度不足，模型对两组都倾向追问；
- `too_strict` 的答案承认“只负责埋点和监控”，模型给 20–27 分，而规则阈值要求 ≥45，类别命名与阈值语义冲突；
- `too_lenient` 的强答案在 full 中有 2 例被给 >90，评分波动；
- 即使 `temperature=0`，两次 judge 与 5 次一致性仍不稳定。

因此：**真实评测链路可用，但 90% 门禁与方差目标未达成，不能对外宣称通过。**

## 9.1 未执行 / 不能宣称

| 项 | 状态 | 原因 |
| --- | --- | --- |
| 30 例 full 达标 | ❌ 未达标 | 16/30，53.33%，门禁 exit 1 |
| 评分一致性达标 | ❌ 未达标 | 方差 19.84、极差 12 |
| 10% 人工抽检 | 🟡 待人工 | 3 例样本已生成，`reviewed=false` |
| 全容器 Compose 起服务 | `not_run` | Docker Hub 网络阻塞 |
| 真实模型原 Spring AI provider 回滚调用 | `not_run` | 无有效 DashScope 凭证；回滚验证由启动 + 单测覆盖 |

## 10. 方案书 13 项验收矩阵

| # | 验收项 | 状态 | 证据 |
| --- | --- | --- | --- |
| 1 | Java 主系统正常启动 | ✅ | `/actuator/health=UP`；22 migrations |
| 2 | Vue 前端无需修改即可调用 | ✅ | 本轮无 `web/` 代码改动；调用契约未变 |
| 3 | Python LangGraph 服务可启动 | ✅ | `/health=ok`；`orchestration graph ready, mcp=sse` |
| 4 | follow_up / evaluate 可执行 | ✅ 真实 LLM 已执行；🟡 质量未达标 | full 30 例 16/30；失败归因见 EVALUATION |
| 5 | interrupt/resume 有真实测试 | ✅ | 单测 + 本机 HTTP 200，trace 不重复 |
| 6 | Java MCP 三工具契约一致 | ✅ | 契约校验名称/类型/required；真实 SSE 调用 |
| 7 | MCP 失败时能够降级 | ✅ | 不可达端口 HTTP 200 + `degraded=true` |
| 8 | 开关关闭时能够回滚 | ✅ | health UP + `PythonOrchestratorRollbackTest` |
| 9 | 30 例评测结构完整 | ✅ | 30 = 6×5；smoke 固定 8 |
| 10 | smoke 低于 90% 会阻断 | ✅ | 8/8、gatePassed；CI 非零退出 |
| 11 | README 与代码/测试结果一致 | ✅ | 387/59/8-of-8/契约；未联调项标注 |
| 12 | 没有第二套业务状态源 | ✅ | Python 无业务表；checkpoint 单轮临时状态 |
| 13 | 未联调项明确标注，不伪造结果 | ✅ | 本文件第 9/9.1 节；full 16/30、一致性未达标均如实记录 |

## 11. 结论

**已真实验证：** Java 主系统启动、3 个 MCP 工具注册、Python SSE MCP 调用、真实 Docker 沙箱判题、interrupt/resume、MCP 失败降级、开关关闭启动、smoke 8/8、工具契约类型一致、真实 LLM full 与 consistency 已执行。

**未达标：** full 30 例 16/30（53.33%，门禁 exit 1）；一致性方差 19.84、极差 12；人工抽检 3 例待填写；全容器 Compose 因 Docker Hub 网络未启动。所有结果均如实记录，未把失败写成通过。