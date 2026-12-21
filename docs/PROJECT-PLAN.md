# AI-Interview Agent Orchestrator 项目方案书（增量改造版）

> 版本：v1.0
> 日期：2026-12-21
> 分支：`codex/python-langgraph-mcp`
> 基线提交：`d729fed`（方案执行前的 master 合并提交；执行基线为 `7af4855`）
> 定位：不是重写 Java 面试系统，而是**面向存量业务的 Agent 决策层灰度迁移样板**。
> 原则：**禁止重头再来**。以下所有工作都基于现有 `orchestration/`、`consumer/.../orchestration/` 与文档增量修改。

> **执行回填（2026-12-21）：** Phase 0～6 已按本方案执行完毕。实际命令、输出与未联调项见 [VERIFICATION.md](VERIFICATION.md)；评测边界见 [EVALUATION.md](EVALUATION.md)。最终真实 full 为 **29/30（96.67%，门禁通过）**、一致性方差 **0.0 / 极差 0.0**（含 5 次采样 + rubric 四档校准）；这是真实结果，不是未联调。第 0～4 节保留的是**执行前**的状态与差距，便于对照；当前真实状态以 VERIFICATION 为准。

---

## 0. 一页结论

### 0.1 当前处于什么状态

**一句话：灰度骨架已经跑通，可以演示“可回滚 + 确定性降级 + MCP 契约”，但距离目标方案书的完整验收还差 5 类能力缺口（预算闭环、三层记忆、Supervisor、真实 judge、全链路证据），另有 1 个工程风险（成果未提交）。**

| 能力 | 当前状态 | 本轮核查证据 |
| --- | --- | --- |
| Java 主系统 / Vue 前端 | ✅ 保持原样 | 无 `web/` 改动；Java 仅新增 adapter、MCP 工具与少量边界字段 |
| Java → Python 灰度调用 | ✅ 已实现 | `PythonOrchestratorAdapter`，开关 `PRACTICE_ORCHESTRATOR_ENABLED` |
| Python LangGraph 两节点 | ✅ 已实现 | `load_context → retrieve → followup → evaluate/emit` |
| interrupt / resume | ✅ 有真实测试 | `tests/test_graph.py`、`tests/test_api.py` |
| Java MCP 三工具 | ✅ 名称/参数契约一致 | `verify_tools_contract.py` 返回 `status=ok` |
| MCP 失败降级 | ✅ 已实现 | `retrieve` 捕获异常；`degraded=true` 有测试 |
| 30 例评测集 / 8 例 smoke | ✅ 结构完整 | 30 = 6 类 × 5；smoke 8 例，实测 8/8 |
| 4200 token 预算 | 🟡 常量与裁剪顺序正确，但**检索内容没有进入预算** | `graph.py` 预算时 `retrieval=""`，之后直接拼检索 JSON |
| 三层记忆 | ❌ 未实现 | 当前只有短期原话；README 已承认滚动摘要/弱项未接入 |
| Supervisor / typed handoff | ❌ 未实现 | `max_steps = 6` 是未使用常量；无路由与 payload 模块 |
| LLM-as-judge / 真实评分 | ❌ 未联调 | `full` 恒为 `not_run`；无独立 judge provider |
| 全容器链路 / 真实判题 | ❌ 未在本轮验证 | 上一轮有本机 SSE 记录；本轮只验证了 Compose 配置解析 |
| Git 工作区 | ❌ 全部改造未提交 | 10 个修改 + 若干新增目录/文件（含本方案书） |

### 0.2 可以对外说 / 不能对外说

**可以如实说：**

- 完成了存量 Spring AI 面试系统的 LangGraph + MCP 灰度外壳。
- Java 仍是业务状态唯一权威，Python 只保存单轮临时状态与脱敏轨迹。
- 有可回滚开关、三工具统一契约、确定性降级、interrupt/resume 测试。
- 8 例 smoke 实测 8/8；Java 387 项测试、Python 59 项测试通过。

**不能对外说（当前证据不足）：**

- “30 例真实模型通过率 90%+”“LLM-as-judge 已跑通”“评分方差 ≤0.3”。
- “`run_code_judge` 已完成真实 Docker 沙箱端到端验证”。
- “Vue → Java → Python → MCP → Java 全容器链路已演示通过”。
- “开发环境 stdio 已验证”（目前 Java 侧只有 webmvc SSE/Streamable HTTP 依赖）。

### 0.3 建议投入

| 范围 | 内容 | 预估 |
| --- | --- | --- |
| 最小可演示版 | 提交基线 + 修上下文预算 + MCP 输出裁剪 + 文档对齐 | 1～1.5 人日 |
| 目标方案书完整版（无真实 LLM） | 上述 + Supervisor/typed handoff + 三层记忆 + 契约类型校验 + 全链路证据 | 3～4 人日 |
| 含真实模型评测 | 再加独立 judge provider、30 例 full、5 次一致性、10% 人工抽检 | +1～2 人日，依赖有效模型凭证与独立 judge 凭证 |

---

## 1. 现状核查

### 1.1 仓库状态

- 当前分支 `codex/python-langgraph-mcp`，最后一次提交是 `d729fed Merge pull request #21 ...`。
- 本轮改造均未提交：
  - 修改：`.github/workflows/build.yml`、`.gitignore`、`README.md`、`consumer/pom.xml`、`AnalysisJobService.java`、`EvaluationRequest.java`、`PracticeFollowUpContext.java`、`PracticeFollowUpService.java`、`application.properties`、`docker-compose.yml`。
  - 新增：`consumer/.../orchestration/`、对应测试、`orchestration/`、`docs/ORCHESTRATION.md`、`docs/MIGRATION-CHECKLIST.md`、`docs/DEMO-2MIN.md`、`docs/tools.json`、`.env.orchestration.example`。
- 风险：这些是当前全部成果，未提交意味着任何清理动作都可能造成不可恢复的损失。**Phase 0 必须先提交。**

### 1.2 已落地模块清单

**Java 侧（保留业务执行权）**

| 文件 | 作用 |
| --- | --- |
| [`PythonOrchestratorAdapter.java`](../consumer/src/main/java/com/zhongyue/interview/orchestration/PythonOrchestratorAdapter.java) | 实现原 `PracticeFollowUpProvider` / `EvaluationProvider`，内部 HTTP 调 Python；开关关闭时 bean 不存在 |
| [`JavaMcpTools.java`](../consumer/src/main/java/com/zhongyue/interview/orchestration/JavaMcpTools.java) | 三个 `@McpTool`：题库检索、代码判题、简历检索 |
| [`JavaMcpToolService.java`](../consumer/src/main/java/com/zhongyue/interview/orchestration/JavaMcpToolService.java) | 业务实现：owner 隔离、结果裁剪、判题租约与硬超时 |
| [`application.properties`](../consumer/src/main/resources/application.properties) | 灰度开关、超时预算、MCP server 配置 |
| [`docker-compose.yml`](../docker-compose.yml) | `full` profile 启动 orchestrator，内部 SSE 访问 backend |

**Python 侧（只做决策）**

| 文件 | 作用 |
| --- | --- |
| [`app/main.py`](../orchestration/app/main.py) | FastAPI `/v1/decisions`、`/v1/decisions/{thread_id}/resume`；5 秒外层预算内 3.5 秒决策 |
| [`app/orchestration/graph.py`](../orchestration/app/orchestration/graph.py) | LangGraph 5 节点、条件路由、interrupt、checkpoint、trace |
| [`app/context.py`](../orchestration/app/context.py) | 4200 token 预算与“检索 → 历史 → 答案”裁剪顺序 |
| [`app/validation.py`](../orchestration/app/validation.py) | Schema → 规则 → 一致性 → repair 最多一次 |
| [`app/evaluation.py`](../orchestration/app/evaluation.py) | 30 例数据加载、smoke 8 例、评分一致性计算 |
| [`app/mcp/client.py`](../orchestration/app/mcp/client.py) | MCP client：stdio / SSE / Streamable HTTP，逐调用 1.5s 超时 |
| [`app/llm.py`](../orchestration/app/llm.py) | OpenAI 兼容结构化 LLM；无凭证时抛 `LlmUnavailable` 走确定性降级 |

**资产与文档**

- Prompt 四件套：`orchestration/resources/prompt/interviewer/` 与 `judge/` 各 4 个文件（模板、vars、schema、3 正例 + 1 反例）。
- 行为集：`tests/cases/agent_cases.jsonl` 30 例；`smoke_cases.jsonl` 8 例。
- 文档：`README.md` 改造章节、`docs/ORCHESTRATION.md`、`docs/MIGRATION-CHECKLIST.md`、`docs/DEMO-2MIN.md`、`docs/tools.json`。
- CI：`.github/workflows/build.yml` 增加 Python 测试、契约校验、smoke、full 骨架。

### 1.3 本轮实测结果（2026-12-21）

| 命令 | 结果 | 说明 |
| --- | --- | --- |
| `.\mvnw.cmd -pl consumer -am test`（JDK 21.0.11） | **387 tests, 0 failures, 0 errors, 20 skipped；BUILD SUCCESS（23.8s）** | 包含 `JavaMcpToolsContractTest` 3、`JavaMcpToolServiceTest` 8、`PythonOrchestratorAdapterTest` 2、`PythonOrchestratorRollbackTest` 1 |
| `uv run pytest -q` | **59 passed, 1 warning（5.95s）** | 覆盖图、API、契约、预算、MCP client、validation |
| `uv run python evaluate.py --mode smoke` | **8/8，passRate=1.0，gatePassed=true，llmIntegrated=false，exit 0** | 走确定性降级路径，不是模型通过率 |
| `uv run python verify_tools_contract.py` | **status=ok** | Java 工具名、Python client 参数名、`docs/tools.json` 一致 |
| `uv run ruff check app tests` | **All checks passed** | 注意：全仓 `ruff check .` 当前有 3 条可自动修复问题（`evaluate.py` 的 `UP017`、`verify_tools_contract.py` 的 `F401/FURB167`），CI 未跑 ruff |
| `docker compose config --quiet` / `--profile full config --quiet` | **均通过** | 只验证配置解析，未启动容器 |

**本轮未复测、不能写成已通过的事项：**

- Java 应用真实启动、Flyway、`Registered tools: 3`（上一轮有记录，本轮未重跑）。
- 本机 SSE MCP 握手与只读工具调用（上一轮有记录）。
- `run_code_judge` 真实 Docker 沙箱判题。
- Vue → Java → Python → MCP 的完整容器链路。
- 真实 LLM 出题/追问/评分、LLM-as-judge、评分一致性真实结果。

### 1.4 当前边界结论

- **单轮临时状态**：checkpointer 为 `InMemorySaver`，完成后清理；`PYTHON_CHECKPOINTER` 配置目前未被读取。
- **工具失败**：初始化失败时图仍启动；`retrieve` 捕获异常后降级为空检索；LLM 不可用时节点走确定性 fallback。
- **业务状态**：Python 没有数据库、没有会话表、没有报告表；只有请求体、单轮图状态、脱敏 trace。
- **前端**：没有改动；Vue 仍调用原 Java 接口。

---

## 2. 目标架构与不可破坏的约束

### 2.1 五条不变式（任何实现都不得破坏）

1. **Java 是业务状态唯一权威**：题库、简历、判题、报告、错题、计划、会话、持久化仍在 Java。
2. **Python 只保存单轮临时状态**：checkpoint + trace；不建业务表、不存业务原文、不复制第二套状态。
3. **MCP Server 固定在 Java**：Python 只做 MCP Client；工具执行权与数据权限在 Java。
4. **Vue 不改**：灰度通过 Java 内部 HTTP 完成；开关关闭即回原 Spring AI Provider。
5. **没有证据就不写通过**：真实 LLM、真实判题、真实全链路的未联调项必须明确标注。

### 2.2 目标链路

```mermaid
flowchart LR
    Vue[Vue 3 前端] --> Java[Java Spring Boot<br/>业务状态权威]
    Java -->|内部 HTTP<br/>总预算 5s| Py[Python FastAPI<br/>LangGraph 决策服务]
    Py -->|MCP Client<br/>Tool 1.5s| MCP[Java MCP Server<br/>题库 / 简历 / 判题]
    MCP --> Java
    Py --> State[单轮临时状态<br/>Checkpoint + Trace]
    Java --> DB[(PostgreSQL)]
    Java --> Redis[(Redis)]
    Java --> Sandbox[Docker 沙箱]
```

### 2.3 “增量改造”的边界

| 类别 | 允许的动作 | 禁止的动作 |
| --- | --- | --- |
| Java | 增加 adapter、MCP 工具、边界字段、配置、测试 | 重写原 Provider、改数据库模型、改前端协议 |
| Python | 增加图节点内部逻辑、上下文/记忆/Supervisor/评测模块 | 建业务表、复制题库/报告、让 Python 提供 MCP Server |
| Vue | 不修改 | 新增页面来证明改造 |
| 数据库 | 不迁移 | 为 Python 建一套业务 schema |
| 评测 | 增加 judge 抽象、报告、门禁 | 用 fixture 结构校验冒充模型通过率 |
| 文档 | 增量修订、补证据 | 删除已有真实结论、伪造未跑结果 |

---

## 3. 差距分析（按目标方案书逐项对照）

| # | 目标项 | 当前实现 | 差距 | 优先级 |
| --- | --- | --- | --- | --- |
| 1 | 最终架构 / 业务边界 | Java 权威、Python 两节点、Vue 不改、MCP 在 Java | 基本达成；需要把“Planner 留在 Java”的边界写清楚 | P1 |
| 2 | LangGraph 图 | 5 节点、条件路由、interrupt/resume、checkpoint、trace | 图正确；trace 的 `tokenEstimate` 用字符数近似，不够准确 | P2 |
| 3 | Supervisor / typed handoff | **无 supervisor 模块**；`max_steps = 6` 未被使用；节点按 `operation` 直接分支 | 缺规则路由、typed payload、步骤预算、汇总器 | **P1** |
| 4 | 上下文 4200 预算 | `TokenBudget` 4200、裁剪顺序正确 | **检索内容未进入预算**：`load_context` 里 `retrieval=""`，`followup/evaluate` 直接拼 `state["retrieved"]` JSON | **P0** |
| 5 | 三层记忆 | 短期原话（turns） | 缺“每 3 轮压缩、保留 1 句原话”的中期记忆；缺长期弱项 Top3 | **P1** |
| 6 | Prompt 四件套 | 两个域均有模板/vars/schema/3 正例+1 反例 | 需要随 `citeSpan` 扩展同步 schema/examples；模板需加记忆区 | P1 |
| 7 | MCP 三工具契约 | 名称/参数一致；owner 隔离；题干/要点/简历片段裁剪 | **`maxContextChars` 字段未使用**；判题 stdout/stderr 未裁剪；契约校验只比参数名，不比类型/必填；检索工具无 Java 侧硬超时 | **P0/P1** |
| 8 | MCP 失败降级 | 初始化失败图仍启动；检索异常降级为空；有测试 | 需要补“单个工具失败 vs 初始化失败”的分离测试与真实证据 | P1 |
| 9 | run_code_judge | 有租约、硬超时、单测 | 未真实调用 Docker 沙箱；需 seed 一个 coding session 做端到端 | P1 |
| 10 | 30 例评测 / 三层断言 | 30 例结构完整；smoke 8 例真实执行 Schema+规则 | **缺 `shouldFollowUp` 与 `citeSpan` 字段**，导致“该不该追问”“引用是否来自当前答案”只能间接断言；**LLM-as-judge 未实现** | **P1** |
| 11 | 评分一致性 | `score_consistency()` 已实现 | 无 CLI、无真实 5 次运行、无报告；目标方差/极差未验证 | P1（依赖真实模型） |
| 12 | CI 门禁 | Java 测试、pytest、契约、smoke、90% 阻断、前端测试 | 有 smoke 阻断；full 恒 `not_run` 且 exit 0；契约类型未校验；未跑 ruff | P1/P2 |
| 13 | 部署 | Compose 配置、full profile、内部 SSE、端口绑定 127.0.0.1、nginx 不转发 MCP | 未启动全容器链路；stdio 开发路径没有 Java 侧支持 | P1/P2 |
| 14 | 文档 | README 改造章节、ORCHESTRATION、MIGRATION、DEMO、tools.json | README 第 7 节有重复段落；`stdio` 表述与实现不符；缺统一方案书、真实评测报告、验证记录 | P0/P2 |
| 15 | Git / 证据 | 所有改造未提交 | 需分阶段提交并打 tag；否则无法回溯“哪一版跑出哪个结果” | **P0** |
| 16 | 生产级 checkpointer | `InMemorySaver` | `PYTHON_CHECKPOINTER=memory` 未生效；Redis TTL 未实现（方案书只要求“可替换”，非必须） | P2 |

### 3.1 三个最容易被面试官追问的点

1. **“你 4200 token 预算真的生效了吗？”**
   目前检索为空时生效；一旦 MCP 返回内容，检索 JSON 会以完整长度进入 Prompt，预算没有覆盖它。必须先修。
2. **“Supervisor 在哪？”**
   当前只有 `operation` 条件分支，没有 Supervisor 路由、typed handoff、步骤预算。README 已写了设计，但代码没有对应模块。
3. **“30 例评测的真实通过率是多少？”**
   目前只有 8 例确定性 smoke 是真实执行的；30 例的模型层没有跑。必须明确回答“结构完整、模型层未联调”，不能报通过率。

---

## 4. 增量方案设计

### 4.1 上下文工程闭环（P0，先修）

#### 目标

让 4200 token 预算对 **system、JD、历史、检索、答案、输出预留** 全部生效，并且可检查、可测试、可演示。

#### 现状问题

- [`graph.py`](../orchestration/app/orchestration/graph.py#L142) 在 `load_context` 里调用 `degrade_context(..., retrieval="")`。
- `retrieve` 之后，[`graph.py`](../orchestration/app/orchestration/graph.py#L183) 直接把 `state["retrieved"]` 序列化进 Prompt，没有再次裁剪。
- trace 里没有记录各区域 token 和降级字段。

#### 改法（不新增图节点）

1. `retrieve` 节点在拿到工具结果后，生成 `retrieval_text = json.dumps(retrieved, ensure_ascii=False)`。
2. 在 `retrieve` 内调用一次 `degrade_context(system, jd, history, retrieval_text, answer, total_limit=settings.max_context_tokens, on_degrade=...)`，把结果写回 `state["context"]`，并生成 `context_report`。
3. `followup` / `evaluate` 只使用 `context["retrieval"]`，不再直接 `json.dumps(state["retrieved"])`。
4. `GraphState` 增加 `context_report: dict`；`OrchestratorResponse` 增加可选 `context` 字段（只放计数和降级字段名，不放业务原文）。
5. trace 增加 `step="context"`，`digest` 为报告摘要；不写原文。
6. 单测：
   - 检索 5000 token 时被裁剪，且 `degradedFields` 包含 `retrieval`；
   - 历史超长时按“检索 → 历史 → 答案”顺序降级；
   - 最终 `sum(字段) + output <= 4200`；
   - 空检索时数值与现在一致，避免回归。

#### 记忆三层（与预算同批完成）

新增 `orchestration/app/memory.py`，只做确定性字符串处理，不调模型、不持久化：

```text
短期：当前题 + 当前回答（原话）
中期：每 3 轮压缩为一行摘要；每组保留 1 句最长/最具体的原话（<=120 字）
长期：weaknessTop3（由 Java 业务数据供给，Python 不计算、不落库）
```

- `FollowUpContext` 增加可选 `weaknessTop3: list[str]`；Java `PythonOrchestratorAdapter` 从现有弱项服务读取 Top3 后传入；没有数据时传空数组，不伪造。
- Prompt vars 增加 `memory_text`；模板增加“记忆摘要”区；`follow-up.vars.json` 增加可选类型。
- 预算顺序变为：先压缩历史，再按“检索 → 历史 → 答案”裁剪；长期弱项占历史预算的一部分。
- 测试：9 轮历史 → 最近 3 轮原话 + 前 6 轮两组摘要 + 每组 1 句引用；输出不超过预算。

#### 验收

- 一条带长检索、长历史的 follow_up 请求返回 `context_report`，显示每区 token 与降级字段。
- 4200 上限有断言；演示时可以直接展示“检索被裁剪”的 trace，而不是口头声称。

---

### 4.2 Supervisor 与 typed handoff（P1）

#### 目标

把“按任务路由 + 结构化汇总”做成一个**规则优先、零额外模型调用**的薄层，证明：
- 不同 Worker 拿不同 payload，而不是整段聊天记录；
- 路由能从状态推导，就不调用模型；
- ~~`max_steps=6` 是真实预算，不是注释。~~
  **变更（2026-12-22）**：图是固定 DAG、没有环，该上限在生产路径不可达，
  属装饰性代码；已连同 `StepBudgetExceeded`、`PlannerPayload`、`build_planner_payload` 一并移除。
  真实的预算是分层超时（5s → 3.5s → 3s → 1.5s）与 4200 token 上下文。

#### 设计

新增 `orchestration/app/orchestration/supervisor.py`（以下为原始设计稿；`PlannerPayload` 与步数预算已按上条变更移除，当前代码只剩 `InterviewerPayload` / `JudgePayload` / `Handoff` / `route` / `aggregate`）：

```python
class PlannerPayload(BaseModel):
    jobDescription: str
    skillProfile: dict | None
    weaknessTop3: list[str]

class InterviewerPayload(BaseModel):
    role: str
    rootQuestion: str
    turns: list[FollowUpTurn]      # 只保留最近窗口
    resumeChunks: list[str]

class JudgePayload(BaseModel):
    questionText: str
    transcript: str
    rubricVersion: str
    evidence: list[str]

class Handoff(BaseModel):
    task: Literal["plan", "follow_up", "evaluate"]
    agent: Literal["planner", "interviewer", "judge"]
    payload: dict
    step: int
```

- `route(request, step) -> Handoff`：
  - `operation=follow_up` → `interviewer`；
  - `operation=evaluate` → `judge`；
  - 不调用 LLM、不读数据库。
- `max_steps=6`：每次路由 `step += 1`；超过则返回确定性降级 + trace `step="supervisor"`，不再进入模型节点。
- `aggregate(state) -> dict`：只汇总结构化结果（followUp 或 evaluation），不拼聊天记录。
- 集成点：`main.decide` 或 `load_context` 入口生成 `Handoff`，写入 state 并记一条 `supervise` trace；`followup/evaluate` 消费 payload。
- **Planner 边界（重要）**：生产环境的 Planner 仍是 Java 出题链路（已存在），Python 不新增公开 `plan` 操作。原始设计里的 `PlannerPayload` 契约已在 2026-12-22 移除（无引用）；如未来确需 Python 侧 Planner，再按**内部 demo-only** 单列，并在文档标注“非生产路径”。
- 测试：
  - 同一状态路由结果稳定；
  - 路由不触发 LLM（用会抛异常的 fake LLM 验证）；
  - `max_steps` 超限进入确定性降级；
  - payload 不含完整历史/报告原文；
  - trace 的 `agent` 正确。

#### 验收

- 一条 follow_up 与一条 evaluate 的响应 trace 中可见 `supervisor → interviewer/judge` 的路由记录。
- 文档中的 Supervisor 表格与代码 payload 字段一一对应。

---

### 4.3 评测三层与真实 judge（P1，真实结果依赖凭证）

#### 4.3.1 先补输出 Schema

当前 [`FollowUpDecision`](../orchestration/app/contracts/models.py#L26) 只有 `followUp` / `reason`，无法直接断言“该不该追问”和“引用是否来自当前答案”。

建议增量扩展（保持向后兼容）：

```python
class CiteSpan(BaseModel):
    quote: str = Field(max_length=300)
    start: int = Field(ge=0)
    end: int = Field(ge=0)

class FollowUpDecision(BaseModel):
    shouldFollowUp: bool | None = None
    followUp: str | None = None
    reason: str | None = None
    citeSpan: CiteSpan | None = None
```

- Java `PracticeFollowUpResult` 继续只读 `followUp` / `reason`；新增字段不影响旧逻辑。
- Prompt `follow-up.schema.json`、`follow-up.v1.md`、`follow-up.vars.json`、`follow-up.examples.jsonl` 同步更新。
- 规则层新增：
  - `shouldFollowUp == (followUp != null)`；
  - `citeSpan.quote` 必须是当前回答的子串；
  - `followUp` 不重复历史问题；
  - `followUp` 长度 ≤60。

#### 4.3.2 judge provider

新增 `orchestration/app/judge.py`：

- `JudgeProvider` 协议 + `OpenAIJudge`（独立 `PYTHON_JUDGE_BASE_URL` / `PYTHON_JUDGE_API_KEY` / `PYTHON_JUDGE_MODEL`）。
- 强制 `temperature=0`；两次调用取中位数。
- 启动时校验 `judge_model != generator_model`；不满足直接拒绝 full 模式（不能静默用同源模型冒充）。
- `MockJudge` 只允许测试使用，报告必须标 `mode=mock`，不计入真实通过率。

#### 4.3.3 full / consistency CLI

`evaluate.py` 增加：

```text
--mode smoke        固定 8 例，确定性，CI 门禁（已有）
--mode full         30 例，三层断言；无凭证时 not_run，exit 0，不伪造
--mode consistency  同一回答跑 5 次，输出均值/方差/极差；目标方差<=0.3、极差<=1
```

- full 报告写入 `orchestration/reports/full-report.md`，包含：
  - 总通过率、分类通过率、失败归因、Top5 案例、与上次对比；
  - 10% 人工抽检：30 × 10% = **3 例**，写入 `reports/human-review.jsonl`，默认 `reviewed=false`；
  - `humanReviewed` 未完成时，报告只能标“待人工复核”，不能标“全部通过”。
- CI 只跑 smoke；full 需要显式凭证，避免把未跑结果写进流水线。
- 保留并测试“低于 90% 返回非零”的门禁；本轮的 monkeypatch 验证方法可继续用。

#### 验收

- 30 例结构、Schema、规则、报告格式完整。
- 有凭证时能生成真实 full 报告；无凭证时明确 `not_run`。
- 评分一致性报告能给出 5 次运行的均值/方差/极差，并明确是否达标。

---

### 4.4 MCP 工具硬化（P0/P1）

#### 4.4.1 输出预算

- `JavaMcpToolService.maxContextChars` 已注入但未使用（[`JavaMcpToolService.java`](../consumer/src/main/java/com/zhongyue/interview/orchestration/JavaMcpToolService.java#L56)）。
- 改法：
  - 三个工具出口统一走 `capPayload(Map<String,Object>)`；
  - `run_code_judge` 的 `stdout` / `stderr` / `compileOutput` 分别截断（建议 600/600/1200 字符），并保证总 JSON ≤ `maxContextChars`；
  - 题库 `stem` 300 字、`points` 3 条已有；简历 600 字已有；补“总量”断言。
- 测试：构造超长输出，断言总长度 ≤4200，且关键字段仍存在。

#### 4.4.2 超时

- 当前只有 `run_code_judge` 走 `withTimeout`；题库/简历是只读查询，仍可能在 DB 慢查询时拖住线程。
- 建议把 `searchQuestionBank` / `searchResumeChunks` 也包进 `withTimeout`，保持 1.5 秒硬上限；Python client 的 1.5 秒仍保留作为跨进程兜底。
- 测试：模拟慢查询，断言 `GATEWAY_TIMEOUT`。

#### 4.4.3 契约类型校验

当前 [`verify_tools_contract.py`](../orchestration/verify_tools_contract.py) 只比较参数名。扩展为：

- 从 Java 源码解析参数类型（`String` / `Integer` / `Boolean`）与 `required`；
- 与 `docs/tools.json` 的 `type` / `required` 比对；
- 校验 `limit` 的 `maximum` 与 Java 侧 `min(limit, 5/3)` 一致；
- 给 `docs/tools.json` 增加 `returns` 说明（字段、裁剪上限），CI 至少校验字段集合。
- 测试：故意改错一个类型，`verify_tools_contract.py` 必须非零退出。

#### 4.4.4 stdio 开发路径

现状矛盾：
- `docs/tools.json` 写 `development: stdio`；`.env.orchestration.example` 写“开发可用 stdio”。
- Java 侧只有 `spring-ai-starter-mcp-server-webmvc`，没有 stdio starter；Python `mcp_stdio_command` 默认 `py`，并不是 Java MCP server。

处理顺序：
1. 先核实 Spring AI 1.1.8 是否支持同一应用内 stdio（若需要独立进程，则做单独 launcher）。
2. 可行则增加 stdio profile / launcher，并写一条真实 stdio 调用证据。
3. 不可行或成本过高，则**修正文档**：开发环境使用 Streamable HTTP/SSE，stdio 仅作为 Python client 预留能力，明确标注未联调。
4. 不允许继续保留“开发支持 stdio”但无证据的表述。

#### 4.4.5 run_code_judge 真实判题

- 在测试库 seed 一个 `coding session + question`，通过 Python MCP client 或 Java 侧调用 `run_code_judge`。
- 记录：租约获取、沙箱执行、`passedCases/totalCases/runtimeMs`、超时分支。
- 若本机 Docker 不可用，明确写“单测覆盖租约/超时；真实沙箱未联调”，不能用单测替代。

---

### 4.5 部署与全链路证据（P1）

#### 目标

证明“Vue 不改、Java 权威、Python 决策、MCP 回 Java、可回滚”不是 PPT。

#### 步骤

1. `docker compose --profile full up -d --build`。
2. 等待 backend healthy；检查 `http://127.0.0.1:8088/actuator/health` 为 `UP`。
3. 检查 orchestrator `http://127.0.0.1:8090/health`。
4. 通过 Vue 页面完成一次练习追问（无真实 LLM 时走确定性降级，明确标注）。
5. 直接 `curl POST /v1/decisions` 验证 follow_up / evaluate。
6. 验证 `interrupt=true` → `resume`。
7. 把 `PYTHON_MCP_SERVER_URL` 指向不可达端口，重启 orchestrator，验证仍返回 200 + `degraded=true`。
8. 设置 `PRACTICE_ORCHESTRATOR_ENABLED=false` 重启 backend，验证 health `UP` 且不再调用 Python；再设回 `true`。
9. 验证 MCP 未暴露到公网：通过 nginx 访问 `/sse`、`/mcp/message` 应为 404/不可达；backend/orchestrator 端口仅绑定 `127.0.0.1`。
10. 证据落到 `docs/evidence/`：命令、时间、关键日志、响应片段；不含 Key、Cookie、业务隐私。

#### 验收

- 至少一次“开关 true / false”对照记录。
- 至少一次“MCP 正常 / 不可达”对照记录。
- 如果容器链路无法在本机跑通，必须在 README/MIGRATION 中写“未联调”，不能只写 Compose 配置通过。

---

### 4.6 文档与演示（P2，最后做）

- **README**：
  - 删除第 7 节重复的 LLM-as-judge 段落；
  - 修正 stdio 表述；
  - 测试数字标注日期/命令；
  - 增加“当前完成度 / 未联调项”小节，链接本方案书。
- **MIGRATION-CHECKLIST**：
  - 增加本方案书的 Phase 状态；
  - 把“本轮真实验收结果”改为可复现命令 + 日期 + commit；
  - 保留“未联调”清单，不删。
- **新增**：
  - `docs/VERIFICATION.md`：每次验收的命令、输出摘要、环境、commit；
  - `docs/EVALUATION.md`：30 例设计、smoke 真实结果、full 未跑原因、judge 契约、一致性目标；
  - `docs/PROJECT-PLAN.md`：本文件。
- **DEMO**：从 2 分钟扩到 3 分钟，覆盖方案书第九节 9 个动作；补 MCP 失败、30 例、开关关闭三步。
- **架构图**：保留 Mermaid；如需图片，导出 `docs/orchestration-architecture.png`，不替换源图。

---

## 5. 执行顺序（核心）

### 5.1 顺序原则

1. **先冻结，再修改**：当前所有成果未提交，先提交再动代码。
2. **先修真实性，再补叙事**：上下文预算、工具输出、契约类型这些会影响“能不能说”的问题优先。
3. **先补决策层，再补评测层**：Supervisor/typed handoff 会改变 payload；评测要基于稳定输出。
4. **先有证据，再写文档**：README、评测报告、演示脚本最后统一对齐。
5. **真实模型与真实判题单独作为“外部依赖阶段”**：没有凭证就明确 not_run，不阻塞确定性演示。

### 5.2 推荐执行顺序（逐项）

| # | 任务 | 依赖 | 产出 | 退出标准 | 预估 |
| --- | --- | --- | --- | --- | --- |
| 0 | 提交基线并打 tag | 无 | 一个干净的 commit + `wip-orchestration-shell` tag | `git status` 干净；测试仍通过 | 0.5h |
| 1 | 修上下文预算（检索进入预算） | 0 | `context_report` + 测试 | 长检索/长历史请求总 token ≤4200；顺序可断言 | 2～3h |
| 2 | 三层记忆（中期压缩 + 长期弱项接口） | 1 | `memory.py` + Prompt 记忆区 + 测试 | 9 轮历史压缩正确；无业务数据落 Python | 3～4h |
| 3 | MCP 输出总量裁剪 + 检索工具超时 | 0 | `capPayload` + `withTimeout` + 测试 | 超长判题输出 ≤4200；慢查询 504 | 2～3h |
| 4 | 契约类型/必填/上限校验 | 0 | 扩展 `verify_tools_contract.py` + `docs/tools.json` | 改错类型能让 CI 非零退出 | 2h |
| 5 | Supervisor + typed handoff | 1 | `supervisor.py` + 路由 trace + 测试 | 路由不调 LLM；`max_steps=6` 生效；payload 不含全文 | 4～6h |
| 6 | FollowUpDecision 增加 `shouldFollowUp` / `citeSpan` | 5 | schema/prompt/examples 同步 | 规则层能断言追问与引用来源 | 2～3h |
| 7 | judge provider + full 三层断言 | 6 | `judge.py` + full 报告 | 无凭证 `not_run`；有凭证生成真实报告 | 5～7h |
| 8 | 评分一致性 CLI + 报告 | 7 | `--mode consistency` | 5 次运行输出均值/方差/极差 | 2h |
| 9 | 全容器链路 + 回滚对照 | 3,5 | `docs/VERIFICATION.md` + 证据 | true/false 与 MCP 正常/失败各有记录 | 3～4h |
| 10 | run_code_judge 真实判题 | 3 | 一次真实沙箱调用记录 | 有或明确“未联调” | 2～3h |
| 11 | stdio 决策与落地 | 4 | 可运行 launcher 或文档修正 | 不再有“支持但未验证”的表述 | 0.5～2h |
| 12 | README/MIGRATION/EVALUATION/DEMO 收口 | 1～11 | 文档与代码一致 | 每条结论都能指向命令/证据 | 3～4h |
| 13 | 最终验收与冻结 | 全部 | 验收矩阵 + tag `v0.1-orchestration-demo` | 13 项清单逐项有状态 | 2～3h |

**关键路径**：0 → 1 → 5 → 6 → 7 → 9 → 12 → 13。
**可并行**：3、4 可与 2 并行；10、11 可与 7 并行。

### 5.3 分阶段交付（给外部/面试官看的里程碑）

| 阶段 | 完成标志 | 可演示内容 |
| --- | --- | --- |
| **M1 现状冻结** | 基线提交 + 本方案书 | 当前 387/59/8-of-8/契约通过 |
| **M2 上下文与工具硬化** | Phase 1 完成 | 4200 预算真实生效、判题输出裁剪、契约类型校验 |
| **M3 Supervisor + 三层评测** | Phase 2/3 完成 | typed handoff trace、30 例三层断言、无凭证 not_run |
| **M4 全链路证据 + 文档冻结** | Phase 4/5/6 完成 | 开关对照、MCP 失败对照、真实/未联调清单 |

---

## 6. 验收矩阵

### 6.1 方案书第十一节 13 项

| # | 验收项 | 当前 | 目标阶段 | 证据位置 |
| --- | --- | --- | --- | --- |
| 1 | Java 主系统正常启动 | ✅ 上一轮记录；本轮未复测 | M4 复测 | `docs/VERIFICATION.md` |
| 2 | Vue 前端无需修改即可调用 | ✅ 无 `web/` 改动 | 保持 | `git status` |
| 3 | Python LangGraph 服务可启动 | ✅ pytest/lifespan 测试 | M4 容器复测 | `orchestration/tests` |
| 4 | follow_up / evaluate 可执行 | 🟡 确定性降级已执行；真实 LLM 未联调 | M3/M4 | smoke + HTTP 记录 |
| 5 | interrupt/resume 有真实测试 | ✅ 单测 + 上一轮 HTTP | M4 复测 | `test_graph.py` / `test_api.py` |
| 6 | Java MCP 三工具契约一致 | ✅ 名称/参数；🟡 类型/返回未校验 | M2 | `verify_tools_contract.py` |
| 7 | MCP 失败时能够降级 | ✅ 测试；🟡 真实链路未复测 | M4 | `test_graph.py` + 证据 |
| 8 | 开关关闭时能够回滚 | ✅ `PythonOrchestratorRollbackTest`；🟡 真实启动未复测 | M4 | 测试 + 证据 |
| 9 | 30 例评测结构完整 | ✅ 30 = 6×5 | 保持 | `agent_cases.jsonl` |
| 10 | smoke 低于 90% 会阻断 | ✅ 8/8 + exit 1 验证 | 保持 | `evaluate.py` + CI |
| 11 | README 与代码/测试一致 | 🟡 数字一致；stdio 表述与重复段落需修 | M4 | README |
| 12 | 没有第二套业务状态源 | ✅ 无 Python 业务表/报告表 | 保持 | 代码审查 |
| 13 | 未联调项明确标注，不伪造结果 | ✅ MIGRATION 已列；需继续维护 | 每阶段 | MIGRATION/VERIFICATION |

### 6.2 方案书额外要求（不在 13 项清单内，但目标明确）

| 项 | 当前 | 目标 |
| --- | --- | --- |
| Supervisor 规则路由 + typed handoff | ❌ | M3 |
| `max_steps=6` 真实生效 | ❌（未使用常量） | M3 |
| 4200 预算覆盖检索 | 🟡（有漏洞） | M2 |
| 三层记忆 | ❌ | M2 |
| `shouldFollowUp` / `citeSpan` | ❌ | M3 |
| LLM-as-judge 独立同源校验 | ❌ | M3 |
| 5 次评分一致性真实结果 | ❌ | M3（有凭证） |
| 10% 人工抽检 | ❌ | M3（生成样本，人工填） |
| 全容器链路 | ❌ | M4 |
| `run_code_judge` 真实判题 | ❌ | M4 |
| stdio 开发路径 | ❌（文档与实现不符） | M2/M4 |
| Redis TTL checkpointer | ❌ | P2，不阻塞 |

---

## 7. 测试与证据规范

### 7.1 固定命令

```powershell
# Java
$env:JAVA_HOME='D:\Program Files\Java\jdk-21.0.11'
.\mvnw.cmd -pl consumer -am test

# Python
cd orchestration
uv run pytest -q
uv run ruff check app tests
uv run python verify_tools_contract.py
uv run python evaluate.py --mode smoke

# 容器配置
docker compose config --quiet
docker compose --profile full config --quiet
```

### 7.2 记录规则

- 每条结果记录：日期、commit、命令、环境（JDK/uv/Docker）、输出摘要、是否使用真实模型。
- “通过”必须有命令与 exit code；“未跑”写 `not_run`；不写“应该可以通过”。
- 真实模型结果单独存 `reports/`，报告标题里标注模型名、judge 模型名、温度、运行次数。
- 人工抽检结果必须写 `reviewed=true/false` 与 reviewer，不得由代码自动置 true。
- 不把 `.env`、Key、Cookie、业务原文写入证据文件。

### 7.3 每个 Phase 的完成定义（DoD）

- 代码：实现 + 单测 + 失败路径测试。
- 测试：本地命令通过；必要时 CI 通过。
- 文档：对应 README/MIGRATION/VERIFICATION 更新。
- Git：一个可回滚的 commit；commit message 说明范围。
- 证据：至少一条可复现命令与输出摘要。

---

## 8. 风险与应对

| 风险 | 影响 | 概率 | 应对 |
| --- | --- | --- | --- |
| 未提交成果丢失 | 高 | 中 | **Phase 0 立即提交并打 tag**；之后每 Phase 提交 |
| 无真实 LLM 凭证 | 高 | 高 | 先做确定性 smoke 与 judge 抽象；full/一致性标 `not_run`；不阻塞 M2/M3 结构交付 |
| 无独立 judge 凭证 | 高 | 高 | judge provider 与同源校验先实现；真实 full 等凭证；报告中明确 |
| Spring AI SSE 多 client 会话限制 | 中 | 中 | 复用服务级持久会话；演示不另开第二个独立 client；在文档写明 |
| Docker 沙箱不可用 | 中 | 中 | 单测覆盖租约/超时；真实判题标未联调；不伪造 |
| 全容器链路启动失败 | 中 | 中 | 先本机 SSE 验证，再 Compose；记录失败日志；不以配置解析代替运行 |
| 上下文预算修复引入回归 | 中 | 中 | 保留空检索旧行为测试；加预算上限断言；先写失败测试再修 |
| 契约扩展破坏 Java adapter | 中 | 低 | `shouldFollowUp` / `citeSpan` 为可选字段；Java 只读原有字段；加跨语言测试 |
| 范围膨胀（Planner/Redis/K8s） | 高 | 中 | Planner 默认留 Java；Redis/K8s 列 P2；不在演示前做 |
| 文档再次与代码漂移 | 中 | 中 | 文档最后收口；每阶段 DoD 包含文档；以命令输出为准 |

---

## 9. 里程碑与工期假设

**人力假设**：1 名全栈/后端工程师，熟悉现有 Java 与 Python 代码；无并行团队。
**时间假设**：从 D0（本方案书确认）开始，按 6～8 小时/人日估算。

| 日期 | 计划 |
| --- | --- |
| D0 | 确认方案；Phase 0 提交基线、打 tag |
| D1 | Phase 1：上下文预算、三层记忆、MCP 输出/超时 |
| D2 | Phase 2：Supervisor + typed handoff；契约类型校验 |
| D3～D4 | Phase 3：Schema 扩展、judge provider、full/consistency 骨架 |
| D4～D5 | Phase 4：全容器链路、回滚对照、run_code_judge（视环境） |
| D5 | Phase 5/6：文档收口、最终验收、打 `v0.1-orchestration-demo` |

**如果只有 1.5 天**：只做 Phase 0 + 1 + 4（最小可演示），Supervisor/三层记忆/judge 留到下一批，不对外宣称已完成。

---

## 10. 立即可执行的第一批任务

1. **提交基线**（Phase 0）：
   - 检查 `git status`，确认没有 `.env`、Key、临时数据库文件；
   - 分逻辑提交：Java 灰度接入、Python 编排壳、评测与文档、CI/Compose；
   - 打 tag `wip-orchestration-shell`。
2. **建立 `docs/VERIFICATION.md`**：把本文 1.3 的 6 条命令与结果原样记录。
3. **写失败测试**：长检索 + 长历史请求，断言总 token ≤4200；当前应失败。
4. **修 `retrieve` 预算**：检索文本进入 `degrade_context`，写回 `context` 与 `context_report`。
5. **补 `memory.py`**：先做中期压缩，再做 `weaknessTop3` 可选字段。
6. **补 MCP 输出裁剪**：`maxContextChars` 真正使用；判题三字段截断。
7. **跑一遍固定命令**：Java 387、Python 59、smoke 8/8、契约 ok；把新结果写进 VERIFICATION。
8. **再决定**：是否进入 Supervisor（Phase 2）或先做全链路证据（Phase 4）。

---

## 附录 A：关键文件地图

```text
consumer/src/main/java/com/zhongyue/interview/orchestration/
  PythonOrchestratorAdapter.java     Java→Python 灰度适配器
  JavaMcpTools.java                  @McpTool 三个工具
  JavaMcpToolService.java            工具业务实现（owner/裁剪/租约/超时）
consumer/src/test/java/.../orchestration/
  JavaMcpToolsContractTest.java
  JavaMcpToolServiceTest.java
  PythonOrchestratorAdapterTest.java
  PythonOrchestratorRollbackTest.java

orchestration/
  app/main.py                        FastAPI 入口 + resume
  app/orchestration/graph.py         LangGraph 图
  app/context.py                     token 预算
  app/validation.py                  Schema/规则/一致性/repair
  app/evaluation.py                  评测与一致性计算
  app/mcp/client.py                  MCP client
  app/llm.py                         LLM 适配
  resources/prompt/interviewer/      四件套
  resources/prompt/judge/            四件套
  tests/cases/agent_cases.jsonl      30 例
  tests/cases/smoke_cases.jsonl      8 例
  tests/                             pytest
  evaluate.py                        smoke/full/consistency CLI（待扩展）
  verify_tools_contract.py           跨语言契约校验（待扩展）

docs/
  ORCHESTRATION.md                   架构与边界
  MIGRATION-CHECKLIST.md             验收与未联调清单
  DEMO-2MIN.md                       演示脚本（待扩 3 分钟）
  tools.json                         唯一工具契约
  PROJECT-PLAN.md                    本方案书
```

## 附录 B：需要确认的默认决策

| 决策 | 推荐默认 | 备选 |
| --- | --- | --- |
| Planner 是否迁到 Python | **不迁**，留在 Java；Python 只保留 typed payload 契约 | 内部 demo-only `plan` 任务，额外 0.5 人日 |
| 开发环境传输 | **Streamable HTTP/SSE**（已有实现），stdio 先修文档 | 新增 stdio launcher（需先做 Spring AI 能力验证） |
| `shouldFollowUp` / `citeSpan` | **加**，可选字段，保持 Java 兼容 | 不加，规则层只能间接断言（不推荐） |
| Redis TTL checkpointer | **暂不做**，InMemorySaver + 清理已够演示 | 生产化时再加 |
| 真实 LLM/judge | 有凭证再做；无凭证明确 `not_run` | 用 mock 报告（不得计入真实通过率） |
| 演示时长 | **3 分钟**（覆盖 9 个动作） | 2 分钟（删减 MCP 失败/30 例细节） |

---

> 本方案书的定位是“可执行的增量改造计划”，不是重新设计。
> 现有 `orchestration/` 与 Java 侧实现全部保留；后续改动以“补缺口、加证据、对齐文档”为主。
> 任何阶段完成后，都必须回到第 6 节验收矩阵更新状态，并把命令与输出写入 `docs/VERIFICATION.md`。
