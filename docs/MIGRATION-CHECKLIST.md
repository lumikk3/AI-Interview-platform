# LangGraph + MCP 灰度迁移验收清单

> 定位：可运行、可回滚、有确定性评测证据的简历展示版。本次展示版控制在 1 个工作日内完成。

## 调用链与状态边界

- Vue 前端接口不变。
- Java 保留出题、报告、错题、计划、题库、简历、代码沙箱及全部持久化。
- Python 只承载 `follow_up` 和 `evaluate` 两个决策节点，只保存单轮临时状态与执行轨迹。
- MCP server 在 Java；Python 只作为 MCP client。
- `PRACTICE_ORCHESTRATOR_ENABLED=false` 时回退到原 `SpringAiPracticeFollowUpProvider` / `SpringAiEvaluationProvider`。

```text
Vue → Java → 内部 HTTP → Python LangGraph → MCP client → Java MCP server
```

## 本轮真实验收结果

- Java 全量测试：`.\mvnw.cmd -pl consumer -am test`，`385 tests, 0 failures, 0 errors, 20 skipped`，`BUILD SUCCESS`。
- Python：`uv sync --extra dev` 成功；`uv run pytest -q` 为 `36 passed, 1 warning`，其中新增测试覆盖 Schema → 规则 → 一致性 → repair 最多一次，以及 repair 后仍失败时的确定性降级。
- 工具契约：`uv run python verify_tools_contract.py` 返回 `status=ok`；Java MCP 工具、Python client 与 `docs/tools.json` 的名称和 camelCase 参数一致。
- Python 静态检查：`uv run ruff check app tests` 返回 `All checks passed!`；边界兜底的宽异常捕获以具名 `noqa` 注释说明，不改变确定性降级语义。
- 行为数据集：`agent_cases.jsonl` 共 30 例，6 类各 5 例；`smoke_cases.jsonl` 固定 8 例。
- smoke：执行 `uv run python evaluate.py --mode smoke`，Schema + 确定性规则断言 `8/8`，`passRate=1.0`、`gatePassed=true`、`llmIntegrated=false`。通过 monkeypatch 构造 `3/8` 结果时，真实执行 `evaluate.main()` 返回 `SMOKE_FAIL_EXIT=1`；CI 已接入该门禁。
- full：保留 Markdown 报告生成逻辑；当前没有独立 judge provider，真实状态为 `not_run`，没有伪造模型通过率。
- 前端：已执行 `npm test -- --run`（`163 passed`）与 `npm run build`（成功，仅有既存的大 chunk 警告）。
- Compose：`docker compose config --quiet` 与 `docker compose --profile full config --quiet` 均通过；orchestrator 只在 `full` profile 启动、依赖 backend `service_healthy`，容器内 SSE 地址为 `http://backend:8088/sse`。
- Java 启动：Windows + JDK 21 连接临时 PostgreSQL `jdbc:postgresql://127.0.0.1:55432/interview` 启动成功；Flyway 完成 22 个迁移，日志显示 `Registered tools: 3`，`/actuator/health` 返回 `UP`。
- MCP/SSE：Python 编排服务使用持久 SSE 会话连接 `http://127.0.0.1:8088/sse`，Java 收到 `/sse` 与 `/mcp/message` 请求，图启动日志为 `orchestration graph ready, mcp=sse`。
- 只读工具：带 `resumeName` 的追问触发 `search_resume_chunks`，evaluate 的检索节点触发 `search_question_bank`，均经真实 SSE MCP 会话调用；临时库无业务 seed 数据，因此结果为空。
- Python HTTP：follow_up、evaluate 均完成一次确定性降级决策；evaluate 返回结构化评分，`degraded=true`。
- interrupt/resume：`thread_id=verify:interrupt:1` 首次返回 `interrupted=true`；`POST /v1/decisions/verify:interrupt:1/resume` 使用 `Command(resume=...)` 恢复后 trace 中 `load_context/retrieve/followup/emit` 各一次，没有重复执行已完成节点。
- MCP 降级：将 MCP 地址指向不可达端口后，初始化在 1.5 秒超时并记录 `MCP 初始化失败或超时，图以降级模式启动`；HTTP follow_up 仍返回 200 与确定性追问，`degraded=true`。
- 回滚边界：`PRACTICE_ORCHESTRATOR_ENABLED=false` 的 Java 实例启动成功且 health 为 `UP`；`PythonOrchestratorAdapter` 不注册，`PythonOrchestratorRollbackTest` 通过。
- `run_code_judge` 未真实执行副作用判题；`JavaMcpToolServiceTest` 已覆盖租约拒绝时不进入沙箱、硬超时返回 `Gateway Timeout`，并覆盖题库题干 300 字、要点 3 条、简历片段 600 字裁剪和 owner 隔离查询。
- 临时数据库：本轮创建的 `ai-interview-pg-verify` 已停止并删除，`55432` 端口已释放；未删除 Docker volume、业务数据、工作区文件或未提交代码。

## 超时与部署核对

- Java 外层请求预算 5000ms，HTTP 读超时 3500ms。
- Python 编排决策 3500ms，LLM 3000ms，MCP tool 1500ms，Java tool 硬超时 1500ms。
- 评估节点使用 `temperature=0`。
- 开发配置支持 stdio；Docker Compose 使用 SSE。
- backend/orchestrator 默认只绑定 `127.0.0.1`，nginx 不转发 MCP 路径，Java MCP endpoint 没有单独向公网暴露。
- compose healthcheck 使用 YAML 数组字符串形式，配置解析通过。

## 已知边界与尚未联调

- **降级链路已验证，真实 LLM 未联调。** 没有有效 DashScope/LLM 凭证，未执行真实模型出题、追问或评分。
- 未生成真实模型通过率、LLM-as-judge 通过率、5 次评分一致性均值和方差；只验证了确定性评测门禁和一致性计算工具。
- LLM-as-judge 尚未接入与生成模型不同源的独立 judge provider，也未执行 10% 人工抽检。
- `run_code_judge` 的真实 Docker 沙箱判题未调用；不要用单测替代“真实判题已联调”的表述。
- Docker 容器间完整 Vue → Java → Python → MCP → Java 端到端链路未启动验证；已完成本机真实 SSE 握手、HTTP 闭环和 Compose 配置解析。
- 当前 Spring AI SSE server 对额外独立 SSE client 的并发/会话生命周期处理有限；本轮第二个独立 client 被 `Session terminated`。Python 编排服务自身的持久 MCP 会话正常，演示应复用服务级会话。
- 生产级容灾、Redis TTL checkpointer、K8s、压测和夜间调度平台不在本次范围。

## 演示入口

- 增量改造方案书（现状、差距、执行顺序）：[PROJECT-PLAN.md](PROJECT-PLAN.md)
- 架构：[ORCHESTRATION.md](ORCHESTRATION.md)
- 2 分钟演示：[DEMO-2MIN.md](DEMO-2MIN.md)
