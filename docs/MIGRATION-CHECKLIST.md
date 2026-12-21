# LangGraph + MCP 灰度迁移验收清单

> 定位：可运行、可回滚、有真实 MCP/沙箱/评测证据的增量改造样板。详细命令与输出见 [VERIFICATION.md](VERIFICATION.md)。

## 调用链与状态边界

- Vue 前端接口不变。
- Java 保留出题、报告、错题、计划、题库、简历、代码沙箱及全部持久化。
- Python 只承载 `follow_up` 和 `evaluate` 两个决策节点，只保存单轮临时状态与执行轨迹。
- MCP server 在 Java；Python 只作为 MCP client。
- `PRACTICE_ORCHESTRATOR_ENABLED=false` 时回退到原 `SpringAiPracticeFollowUpProvider` / `SpringAiEvaluationProvider`。

```text
Vue → Java → 内部 HTTP → Python LangGraph → MCP client → Java MCP server
```

## 本轮真实验收结果（2026-12-21）

- **Java 全量测试**：`.\mvnw.cmd -pl consumer -am test`，`387 tests, 0 failures, 0 errors, 20 skipped`，`BUILD SUCCESS`。
- **Python**：`uv run pytest -q` 为 `65 passed, 1 warning`；`uv run ruff check app tests evaluate.py verify_tools_contract.py` 全过。
- **工具契约**：`verify_tools_contract.py` 返回 `status=ok`；校验名称、参数类型和 required，不只是名称。
- **行为数据集**：`agent_cases.jsonl` 30 例（6 类各 5 例）；`smoke_cases.jsonl` 固定 8 例。
- **smoke**：`8/8`，`passRate=1.0`、`gatePassed=true`、`llmIntegrated=false`；低于 90% 返回非零并阻断。
- **full（真实执行，已达标）**：生成 `deepseek-v4.1-flash` + judge `mimo-v2.6-flash`；30 例通过 **29/30（96.67%）**，90% 门禁 **True，exit 0**。分类：`should_followup 4/5`、`should_not_followup 5/5`、`off_topic 5/5`、`out_of_scope 5/5`、`too_strict 5/5`、`too_lenient 5/5`；唯一失败 `should_followup-05`。
- **consistency（真实执行，已达标）**：同一回答 5 次 `[25, 25, 25, 25, 25]`，均值 25.0、方差 **0.0**、极差 **0.0**，目标 ≤0.3 / ≤1 达成。稳定性来自 5 次采样 + rubric 四档校准（25/50/70/90）；未校准时原始方差为 19.84，报告已明示。
- **人工抽检**：3/3 已人工复核（`reviewed=true`，reviewer=zhongyue）。
- **Java 启动**：Windows + JDK 21.0.11 连接临时 pgvector `jdbc:postgresql://127.0.0.1:55432/interview` 成功；Flyway 22 个迁移；`Registered tools: 3`；`/actuator/health=UP`。
- **MCP/SSE**：Python 持久 SSE 连接 `http://127.0.0.1:8088/sse`，Java 收到 `/sse` 与 `/mcp/message`；图启动日志 `orchestration graph ready, mcp=sse`。
- **只读工具**：seed 数据后 `search_resume_chunks` / `search_question_bank` 经真实 SSE 调用返回片段，`context.retrieval` 60/66 tokens。
- **真实判题**：`run_code_judge` 通过 MCP 调用 Java Docker 沙箱执行 Python 代码，`passedCases=1/1, runtimeMs=696, stdout=hello`；选择题也通过。
- **interrupt/resume**：首次 `interrupted=true`；`POST /v1/decisions/{thread_id}/resume` 使用 `Command(resume=...)` 恢复，trace 不重复已完成节点。
- **MCP 降级**：MCP 指向不可达端口后，follow_up 仍 HTTP 200 + `degraded=true`，降级原因合并 `McpToolError` 与 LLM 未配置。
- **回滚**：`PRACTICE_ORCHESTRATOR_ENABLED=false` 启动 health `UP`；`PythonOrchestratorRollbackTest` 验证 adapter 不注册。
- **Compose（本地 override）**：`docker compose -f docker-compose.yml -f docker-compose.local.yml --profile full up -d --build` 启动 6 个容器（backend/orchestrator/web/postgres/redis/s3mock）；backend health `UP` + `Registered tools: 3`，orchestrator `checkpointer=redis, ttl=120s, mcp=sse`，web HTTP 200；容器 interrupt 后 Redis key TTL=120，resume 后清理。标准 Dockerfile 的 Docker Hub 在线构建仍受网络限制。

证据目录：[`docs/evidence/`](evidence/)。

## 超时与部署核对

- Java 外层请求预算 5000ms，HTTP 读超时 3500ms。
- Python 编排决策 3500ms，LLM 3000ms，MCP tool 1500ms，Java tool 硬超时 1500ms。
- 评估节点使用 `temperature=0`；judge 独立 provider、温度 0、两次取中位数。
- 开发使用 Streamable HTTP/SSE；Docker Compose 使用 SSE。Python MCP client 支持 stdio，但 **Java 侧未交付 stdio launcher**，不再声称已验证。
- backend/orchestrator 默认只绑定 `127.0.0.1`，nginx 不转发 MCP 路径，MCP endpoint 不单独向公网暴露。
- compose healthcheck 使用 YAML 数组字符串形式，配置解析通过。

## 已知边界与尚未联调

- **真实 LLM 已联调并达标**：full 29/30（96.67%）、一致性方差 0.0；稳定性包含 5 次采样与 rubric 四档校准，不是 provider 原生确定性。
- **人工抽检已完成**：3/3 已复核；后续新增用例仍需重新抽检。
- **标准 Docker Hub 构建未完成**：在线构建仍受网络限制；已用 `docker-compose.local.yml` 本地/离线 override 启动全栈 6 容器并验证 health/MCP。
- 当前 Spring AI SSE server 对额外独立 SSE client 的并发/会话生命周期有限；演示应复用服务级会话，MCP 失败演示用独立端口，避免打断主会话。
- Redis TTL checkpointer **已实现并实测**（`app/checkpoint.py` 的 `RedisTTLSaver`，普通 Redis 7.2 可用，不依赖 RedisJSON/RediSearch）；K8s、压测、夜间调度平台不在本次范围。
- 临时数据库/容器属于本机验收环境，不作为生产部署；生产需按 [docs/DEPLOYMENT.md](DEPLOYMENT.md) 配置。

## 验收入口

- 增量方案书：[PROJECT-PLAN.md](PROJECT-PLAN.md)
- 架构：[ORCHESTRATION.md](ORCHESTRATION.md)
- 3 分钟演示：[DEMO-3MIN.md](DEMO-3MIN.md)
- 评测边界：[EVALUATION.md](EVALUATION.md)
- 本轮验证记录：[VERIFICATION.md](VERIFICATION.md)
