# Light-Interview

> **⚠️ 项目定位（先说清楚，避免混淆）**
>
> 本仓库是开源项目 [Light-Interview](https://github.com/xgwangdl/AI-Interview) 的**编排层改造分支**，**不是从零实现的独立项目**。
>
> - **上游平台（由原作者 xgwangdl 实现，非本仓库作者编写）**：Spring Boot 业务后端（面试会话、简历、题库、判题沙箱、配额、通知等）、Vue 前端、数据库 schema 与迁移、鉴权与安全基线。
> - **本仓库作者 ZhongYue 负责的改造**：Python LangGraph 编排服务与 MCP 契约、Supervisor 交接、评测体系、灰度开关与部署文档。
> - 改造的完整边界、证据与取舍见 [我的贡献范围与改造边界](docs/CONTRIBUTION-SCOPE.md)。

### 从岗位 JD 到真实开口回答的 AI 面试训练系统

把“我知道该怎么答”，练成“我真的答得出来”。

Light-Interview 是一个开源 AI 面试训练系统：输入目标岗位、JD 和简历，完成一次可录制、可回放、可评分、可重练的模拟面试。

它不只给你一段聊天式评价，而是把一次练习变成完整闭环：

- 录下真实回答，生成逐题转写和结构化反馈；
- 回到视频时间点查看回答证据；
- 对低分回答进行改写、重录和前后对比；
- 把薄弱题目放进错题本和每日训练计划；
- 用 Docker 隔离沙箱真实运行 Java、Python、C++、JavaScript、Go 代码题。

适合准备校招、社招、转岗和技术晋升面试的开发者。

> **在线体验：[https://5aicv.cn](https://5aicv.cn)**
>
> 无需安装即可打开。已启用 HTTPS，可直接使用麦克风和摄像头进行录制练习。

[![CI](https://github.com/lumikk3/AI-Interview-platform/actions/workflows/build.yml/badge.svg?branch=master)](https://github.com/lumikk3/AI-Interview-platform/actions/workflows/build.yml)
[![Backend tests](https://img.shields.io/badge/backend_tests-387-brightgreen.svg)](#工程质量)
[![Frontend tests](https://img.shields.io/badge/frontend_tests-163-brightgreen.svg)](#工程质量)
[![Java](https://img.shields.io/badge/Java-21-orange.svg)](https://adoptium.net/)
[![Spring AI](https://img.shields.io/badge/Spring_AI-1.1-6DB33F.svg)](https://spring.io/projects/spring-ai)
[![Vue](https://img.shields.io/badge/Vue-3.5-42B883.svg)](https://vuejs.org/)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

[在线体验](https://5aicv.cn) · [快速开始](#快速开始) · [先看演示](#先看演示) · [训练闭环](#一套完整的训练闭环) · [核心能力](#核心能力) · [技术拆解](#为什么不是套壳-demo) · [使用手册](docs/USER-GUIDE.md) · [项目架构](docs/ARCHITECTURE.md) · [安全策略](SECURITY.md) · [English](docs/README.md)

<p align="center">
  <img src="docs/images/08-session-avatar-speaking.png" alt="Light-Interview 模拟面试界面" width="92%" />
</p>

<p align="center">
  <sub>真人形象数字人面试官 · 语音播报 · 音量驱动嘴型 · 逐题录制 · 可回放复盘</sub>
</p>

## 先看演示

以下演示均使用当前版本重新录制（2026-10-18）：

| 演示 | 时长 | 内容 |
| --- | ---: | --- |
| [产品总览](docs/demo-tour.mp4) | 26 秒 | 登录、训练总览、练习配置、笔试与报告 |
| [模拟面试](docs/demo-interview.mp4) | 14 秒 | 设备检测、数字人提问与逐题录制 |
| [复盘报告](docs/demo-report.mp4) | 16 秒 | 评分、转写、回答改写与示范回答 |

如果这个项目让你觉得“我真的可以拿它练一次面试”，欢迎点一个 Star。Star 会帮助更多正在准备面试的人发现它，也会帮助项目继续完善真实求职场景。

## 一套完整的训练闭环

```mermaid
flowchart LR
    A[岗位 / JD / 简历] --> B[AI 生成并自检题目]
    B --> C[视频面试 / 代码笔试]
    C --> D[转写与结构化评分]
    D --> E[逐题报告与视频证据]
    E --> F[错题本 / 今日训练 / 回答改写]
    F --> C
```

和多数“对话框式 AI 面试”相比，Light-Interview 更接近一条真正可重复使用的训练流水线：

| 你得到的不是 | 而是 |
| --- | --- |
| 一段无法验证的 AI 评价 | 可回到录像时间点的逐题证据 |
| 一个看似能判题的聊天窗口 | 禁网、限时、限内存的 Docker 判题沙箱 |
| 练完就散的一次性体验 | 目标、连续记录、错题本、周报和重练闭环 |
| 只适合演示的页面 | 有迁移、测试、CI、限流、额度和故障恢复的完整应用 |

## 核心能力

### 面试训练

- 界面支持简体中文、English、日本語；语言跟随账号保存在个人设置中，退出登录会清理本地语言状态。
- AI 根据目标岗位、JD 和简历生成题目，支持技术面、行为面、不同难度与面试官风格。
- 真人形象数字人播报问题，支持提问、聆听、录制、追问等状态；嘴型由音量驱动，不冒充音素级同步。
- 浏览器逐题录制，也可使用连续面试模式；每题可暂停、重录和回放。
- 追问会根据回答质量决定是否继续；同一道题最多两轮，避免机械式固定流程。
- 报告包含内容相关性、完整度、专业性、STAR、逻辑、语速、停顿和口头禅等维度。
- 转写可人工校正后单题重评；回答可 AI 改写、照着重录，并保留旧版本做前后对比。

### 笔试与上机

- Monaco 网页 IDE，支持 Java、Python、C++、JavaScript、Go。
- 五种题型：上机编程、SQL、编程填空、选择题、简答题。
- 代码在一次性 Docker 容器中运行：禁网、只读文件系统、限制 CPU / 内存 / 进程数与执行时间。
- AI 出题后先运行参考解生成预期输出；参考解跑不通的题不会发给用户。
- 隐藏用例只显示“第 N 个用例未通过”，既保留反馈也不直接泄露答案。

### 成长与留存

- 一个求职目标对应公司、岗位、JD、面试日期和每日 3 题计划。
- 低于 75 分的题进入错题本，可一键重练到过线。
- 周报汇总计划完成率、维度变化、最佳进步和下一周建议。
- 英语口语练习：场景对话、即时纠错、四项复盘；支持手打降级。
- 多角色学习小组：助教布置作业、查看完成看板；学员求助、匿名互评。
- 简历库支持上传解析、从零生成、按 JD 优化，并导出 Markdown / Word / PDF。

### 产品与工程细节

- 账号注册、个人资料、主题色、字号与减弱动效设置。
- AI 调用额度按账号计数，成本有上限；排队中的分析任务会顺延而不是直接失败。
- 录像默认保留 7 天，可随时删除；支持本地磁盘或 S3 兼容对象存储。
- 大文件分片上传与断点续传；分析与媒体接口均有归属校验。
- 三套主题：松绿、藏青、赭橙；桌面与手机布局均已适配。

## 快速开始

### 本机开发（打开 5173）

需要 Docker Desktop、Java 21、Maven、Node.js 和 Git。

```bash
git clone https://github.com/lumikk3/AI-Interview-platform.git
cd AI-Interview
cp .env.example .env

# 终端 1：基础设施
docker compose up -d postgres redis s3mock

# 终端 2：后端
mvn -B package -DskipTests
java -jar consumer/target/consumer-0.0.1-SNAPSHOT.jar

# 终端 3：前端
npm --prefix web ci
npm --prefix web run dev
```

Windows PowerShell 把 `cp` 换成：

```powershell
Copy-Item .env.example .env
```

后端和前端都启动后，打开：

<http://localhost:5173>

```text
演示账号：smoke / 123456
```

更完整的 Windows 本地启动、重启、停止和排错步骤见
[本地启动手顺](docs/LOCAL-STARTUP.md)。

### 完整 Docker（打开 8080）

如果不想分别启动 Java 和 Node：

```bash
docker compose --profile full up -d --build
```

完成后打开 <http://localhost:8080>。这个入口由 nginx 提供，和本机 Vite 的 `5173` 是两个不同端口。

在 `.env` 中至少设置：

```dotenv
AUTH_TOKEN_SECRET=换成一个仅本地使用的长字符串
Ali_API_KEY=你的百炼 API Key
```

没有 API Key 时，可先使用 `stub` 转写与评分体验完整界面：

```dotenv
Ali_API_KEY=local-placeholder
PRACTICE_ASR_PROVIDER=stub
PRACTICE_EVALUATION_PROVIDER=stub
```

### Docker 镜像

正式版本会把前后端镜像发布到 GitHub Packages。以 `v0.2.0-beta.1` 为例：

```bash
docker pull ghcr.io/lumikk3/light-interview-backend:0.2.0-beta.1
docker pull ghcr.io/lumikk3/light-interview-web:0.2.0-beta.1
```

镜像页面：[GitHub Packages](https://github.com/lumikk3?tab=packages) · [版本发布](https://github.com/lumikk3/AI-Interview-platform/releases)

## 为什么不是套壳 Demo

### 题目先自检，再交给用户

编程题不是让模型“猜一个标准答案”。系统先生成题面和参考解，把参考解放进沙箱运行，用真实输出生成用例；只有参考解自己通过全部用例，题目才会被使用。

### 判题边界真的落到了容器参数

```text
--network none
--memory 256m --memory-swap 256m
--cpus 0.5 --pids-limit 64
--read-only --tmpfs /tmp:rw,size=64m
```

编译和运行分别限时，输出落盘后再读取，超时后强制清理容器。它不能替代生产级隔离集群，但已经明显超出“只检查代码文本”的演示级实现。

### 分析流水线可以恢复

<details>
<summary>展开技术细节</summary>

- 分析任务数据库持久化，进程重启后继续处理。
- 原子领取任务，多实例不会重复评分。
- 指数退避重试，超过上限进入死信队列。
- 卡死任务会被回收，供应商调用有超时。
- Prometheus 暴露队列长度、失败率、重试和死信指标。
- 上传支持分片、合并、断点查询和清理。

</details>

### 不是只做了前端

| 层 | 实现 |
| --- | --- |
| 后端 | Java 21 · Spring Boot 3.4 · Spring AI 1.1.8 · Spring AI Alibaba |
| 前端 | Vue 3.5 · Vite 6 · Element Plus · Pinia · Monaco Editor |
| 数据 | PostgreSQL 16 + pgvector · Redis 7 · Flyway |
| 媒体 | MediaRecorder · ffmpeg · Paraformer ASR · Sambert TTS |
| 执行 | Docker 隔离沙箱 · SQLite · 5 种编程语言 |
| 运维 | Actuator · Prometheus · 额度护栏 · 重试与死信队列 |

## 工程质量

- 后端 **312** 个测试通过，13 个依赖外部环境的测试按配置跳过；集成环境下仅 7 个跳过。
- 前端 **145** 个测试通过，生产构建通过。
- 浏览器认证冒烟使用系统 Chrome，可重复验证登录、注册、空值提示和路由保护。
- GitHub Actions 执行后端测试、前端测试、数据库/S3 集成测试和五语言 Docker 沙箱测试。
- 已完成真实 PostgreSQL、Redis、S3 兼容存储和真实模型供应商的链路验证。
- 当前已知边界：数字人口型是按音量驱动，不是音素级同步；L2 流式外语通道默认关闭。

完整验证记录见 [docs/STATUS.md](docs/STATUS.md)。

## 目录结构

```text
consumer/    Spring Boot 后端、AI 能力、判题沙箱、数据库迁移
common/      统一响应、异常、JWT 与共享工具
web/         Vue 3 前端与 Monaco 代码编辑器
scripts/     冒烟测试、端到端验证与截图脚本
docs/        使用手册、架构、部署、需求与验证记录
```

## 主要接口

<details>
<summary>展开 API 摘要</summary>

```text
POST   /login                                登录
POST   /register                             注册
POST   /api/v1/practice-sessions             创建练习
POST   /api/v1/practice-sessions/question-plan  生成面试题
POST   /api/v1/answers/{id}/media            上传回答录像
POST   /api/v1/practice-sessions/{id}/complete  完成并入队分析
GET    /api/v1/practice-sessions/{id}/report 逐题报告

GET    /api/v1/coding-sessions/capabilities  判题能力与语言
POST   /api/v1/coding-sessions               生成笔试题
POST   /api/v1/coding-sessions/{id}/questions/{q}/run      运行示例
POST   /api/v1/coding-sessions/{id}/questions/{q}/submit   提交判题
GET    /api/v1/coding-sessions/{id}/report   笔试报告
```

</details>

## 本地开发与验证

```bash
# 后端测试
mvn -B clean package

# 前端测试与构建
npm --prefix web test
npm --prefix web run test:e2e
npm --prefix web run build

# HTTP 冒烟测试
pwsh scripts/smoke-test.ps1 -Name smoke -Code 123456

# 真实模型链路
pwsh scripts/e2e-real-providers.ps1
```

详细部署、环境变量、存储模式和对象存储切换见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

Agent 迁移架构图见 [docs/ORCHESTRATION.md](docs/ORCHESTRATION.md)，面试演示流程见 [docs/DEMO-3MIN.md](docs/DEMO-3MIN.md)。增量改造方案书（现状、差距、执行顺序）见 [docs/PROJECT-PLAN.md](docs/PROJECT-PLAN.md)，迁移相关文件与真实验证结果汇总在 [docs/MIGRATION-CHECKLIST.md](docs/MIGRATION-CHECKLIST.md)。

---

## Python LangGraph + MCP 灰度编排（改造说明）

这次改造不是“用 Python 把 Java 全部重写”。它是**灰度迁移外壳**：只把 `follow_up` 与 `evaluate` 两个决策节点迁到 Python，Java 仍是业务事实的唯一来源。完整方案书见 [docs/PROJECT-PLAN.md](docs/PROJECT-PLAN.md)，验收记录见 [docs/VERIFICATION.md](docs/VERIFICATION.md)，评测边界见 [docs/EVALUATION.md](docs/EVALUATION.md)。

### 1. 边界与数据所有权

```text
Vue → Java(不变) → 内部 HTTP → Python LangGraph → MCP client → MCP server(Java)
```

- **Python 只负责**：一轮追问决策 `follow_up`、一轮评分决策 `evaluate`、该轮临时上下文与执行轨迹。
- **Java 继续负责**：出题、报告、错题本、训练计划、持久化、题库、简历、代码沙箱、额度租约与最终业务校验。
- Python checkpointer 只保存一轮临时图和执行轨迹，不是第二套业务状态源。默认 `InMemorySaver`；已实现 `RedisTTLSaver`（`PYTHON_CHECKPOINTER=redis` + `SETEX` TTL），仍只存临时状态，不存答案、报告或题库事实。
- `thread_id = session_id:turn_no`，Java adapter 使用 `sessionId:round`；没有 sessionId 时以 `answerId` 哈希兜底。
- 正常 Java 调用携带完整回答，图直接执行；显式设置 `useInterrupt=true` 且答案为空时，图在 `load_context` 用 `interrupt()` 挂起，`POST /v1/decisions/{thread_id}/resume` 用 `Command(resume=answer)` 恢复。幂等来自同一个 checkpoint。

### 2. 可回滚开关与调用链

`PRACTICE_ORCHESTRATOR_ENABLED=false` 时，`PythonOrchestratorAdapter` 不创建，仍走原有 `SpringAiPracticeFollowUpProvider` / `SpringAiEvaluationProvider`；为 `true` 时由内部 HTTP 调 Python。前端接口不变，因此可以按账号、环境或灰度批次切换。

### 3. 三个 MCP 工具与统一契约

| 工具 | 用途 | 硬约束 |
| --- | --- | --- |
| `search_question_bank` | 从 Java 题库检索 | 最多 5 条；题干 ≤300 字；每条要点 ≤3 条 |
| `run_code_judge` | Java Docker 沙箱判题 | **唯一有副作用**；`ModelCallGuard` 沙箱租约 + 1.5 秒硬超时；输出裁剪 |
| `search_resume_chunks` | 按 owner 检索简历片段 | 最多 3 段；每段 ≤600 字；作为 Agent 的 RAG 工具 |

Java 侧用 MCP 注解暴露三个工具，Python 侧 MCP client 使用相同工具名、参数名和类型。参数 camelCase 统一为：`ownerId`、`sessionId`、`questionId`、`visibleOnly`。契约 dump 在 [`docs/tools.json`](docs/tools.json)，CI 校验名称、参数类型和 required；`JavaMcpToolService.maxContextChars` 现在真正用于工具回包总预算，判题 stdout/stderr/compileOutput 分别裁剪。

### 4. 上下文工程

Prompt 四件套放在 `orchestration/resources/prompt/<domain>/`：模板、变量契约、输出 Schema、3 个正例 + 1 个反例。

Token 预算总上限 **4200**：system 800、JD 摘要 400、历史 1200、检索 800、答案 600、输出预留 400；超出时按 **检索 → 历史 → 答案** 顺序确定性裁剪。检索结果在 `retrieve` 节点进入预算，响应返回 `context` 报告（各区域 token、降级字段、是否超预算），不再出现“检索绕过预算”。

记忆三层：

- 短期：当前轮问答原话；
- 中期：每 3 轮压缩，每组保留 1 句候选人原话；
- 长期：`weaknessTop3` 由 Java 弱项服务供给，Python 只接收、不落库。

### 5. Supervisor 与 typed handoff

Supervisor 不是“多个 Agent 群聊”，而是规则优先的路由器与结果汇总器：

- `follow_up → interviewer`，`evaluate → judge`；路由只从 `operation` 推导，不调用模型；
- 传给 Worker 的是 `InterviewerPayload` / `JudgePayload` 结构化 payload，不是完整聊天记录；
- `max_steps=6` 是真实预算，超限抛 `StepBudgetExceeded`；
- Planner 生产路径仍在 Java，Python 只保留 `PlannerPayload` 契约，不新增公开 `plan` 操作；
- trace 返回 `step/agent/tool/latencyMs/tokenEstimate/digest`，不存业务原文。

### 6. 超时与降级

超时逐层递减：**Java 外层上限 5s（默认读超时 3.5s）→ Python 编排 3.5s → LLM 3s → MCP tool 1.5s**。

- MCP 初始化失败不会阻止 Python 图启动；检索降级为空，决策仍可走 LLM 或确定性 fallback；降级原因会合并，不会只保留最后一个。
- LLM 未配置或超时时，`follow_up` 用短答/缺题保护，`evaluate` 输出确定性低置信评分；Java `EvaluationResultValidator` 仍做最终兜底。
- Python 侧校验链为 `Schema → 规则 → 一致性 → repair 最多 1 次`：追问检查 `shouldFollowUp`、重复问题、`citeSpan.quote` 是否逐字来自当前回答；评分检查总分/五维均分偏差与 `evidence.quote` 原文落地。
- MCP 初始化有 1.5 秒外层超时；SSE 端点不可达时 Python 图仍启动，并把工具调用快速降级为空检索。

### 7. Agent 行为评测

`orchestration/tests/cases/agent_cases.jsonl` 提供 **6 类 × 5 例 = 30 例**：该追问、不该追问、答非所问、超纲、评分偏严、评分偏松。每例有三层断言：

1. Schema：Pydantic 结构、类型、必填与取值范围；
2. 规则：是否该追问、是否重复历史、`citeSpan` 是否来自当前答案、评分区间；
3. LLM-as-judge：独立 provider、温度 0、两次取中位数、10% 人工抽检。

smoke 固定 8 例，PR 阶段真实执行确定性图路径，低于 90% 非零退出并阻断合并。full 30 例与 consistency 5 次评分需要真实生成模型 + 独立 judge 凭证；未配置时明确输出 `not_run` 并生成报告，不伪造通过率。人工抽检生成 3 例 `human-review.jsonl`，本轮 3/3 已复核。

### 8. 启动与验证

```bash
# Python（本地）
cd orchestration
uv sync --extra dev
uv run pytest -q
uv run ruff check app tests evaluate.py verify_tools_contract.py
uv run python verify_tools_contract.py
uv run python evaluate.py --mode smoke
# 真实 full（需要 .env 里的 PYTHON_LLM_* / PYTHON_JUDGE_*）
# PowerShell 先临时覆盖超时与稳定性参数：
#   $env:PYTHON_LLM_TIMEOUT_SECONDS='60'
#   $env:PYTHON_JUDGE_TIMEOUT_SECONDS='60'
#   $env:PYTHON_DECISION_TIMEOUT_SECONDS='240'
#   $env:PYTHON_SCORE_SAMPLES='5'; $env:PYTHON_SCORE_BANDS='true'
uv run python evaluate.py --mode full --gate
uv run python evaluate.py --mode consistency --case-id too_lenient-01

# Java 21
export JAVA_HOME=/path/to/jdk-21
./mvnw -pl consumer -am test

# Docker：标准构建需要能访问 Docker Hub；受限网络用本地 override（复用已构建 jar/dist）
docker compose config --quiet
docker compose --profile full config --quiet
docker compose -f docker-compose.yml -f docker-compose.local.yml --profile full up -d --build
```

### 8.1 本轮真实验收结果与边界

本轮在 Windows + JDK 21.0.11 上连接临时 pgvector `127.0.0.1:55432/interview` 启动 Java 应用：Flyway 完成 22 个迁移，`Registered tools: 3`，`/actuator/health=UP`。Python 使用持久 SSE 会话连接 `http://127.0.0.1:8088/sse`，`follow_up` 与 `evaluate` 均经真实 MCP 会话调用 `search_resume_chunks` / `search_question_bank`，seed 数据返回检索片段（context `retrieval` 60/66 tokens）；`run_code_judge` 真实调用 Java Docker 沙箱执行 Python 代码，返回 `passed=1/1, runtimeMs=696`。interrupt/resume 返回 200，恢复后的 trace 不重复已执行节点。将 MCP 指向不可达端口后，HTTP 仍返回 200 + `degraded=true`，降级原因同时包含 `McpToolError` 与 LLM 未配置。`PRACTICE_ORCHESTRATOR_ENABLED=false` 的 Java 实例 health 为 `UP`，`PythonOrchestratorRollbackTest` 验证 adapter 不注册。

受限网络下，Docker Hub 标准构建仍不可用；已提供 [`docker-compose.local.yml`](docker-compose.local.yml) + [`Dockerfile.local`](Dockerfile.local) + [`web/Dockerfile.local`](web/Dockerfile.local)，复用已构建 jar/dist 和 DaoCloud 镜像。实测 6 个容器全部启动：backend（58088）、orchestrator（58090）、web（58080）、postgres（55433）、redis（56379）、s3mock（59090）；backend health `UP`、`Registered tools: 3`，orchestrator `checkpointer=redis, ttl=120s, mcp=sse`，web 返回 200，容器内 `follow_up` 经 SSE MCP 成功走到 `retrieve`；interrupt 后 Redis key TTL=120s，resume 后清理。

Redis TTL checkpointer 已实现并实测：`app/checkpoint.py` 的 `RedisTTLSaver`（普通 Redis SETEX，不依赖 RedisJSON/RediSearch）；实际 interrupt 后 key TTL=120s，重启服务并强制过期后 resume 返回 404。启用方式：`PYTHON_CHECKPOINTER=redis` + `PYTHON_REDIS_URL` + `PYTHON_CHECKPOINT_TTL_SECONDS`。

固定结果：Java **387 tests, 0 failures, 0 errors, 20 skipped；BUILD SUCCESS**；Python **65 passed**；smoke **8/8, passRate=1.0, llmIntegrated=false**；契约校验 **status=ok（名称/类型/required）**。

**真实模型评测（2026-12-21，已达标）：** 生成模型 `deepseek-v4.1-flash`、独立 judge `mimo-v2.6-flash`。30 例 full 通过 **29/30（96.67%）**，90% 门禁 **True**；分类为 `should_followup 4/5`、`should_not_followup 5/5`、`off_topic 5/5`、`out_of_scope 5/5`、`too_strict 5/5`、`too_lenient 5/5`。唯一失败是 `should_followup-05`（该追问但没追问）。

同一回答跑 5 次评分：`[25, 25, 25, 25, 25]`，均值 25.0、方差 **0.0**、极差 **0.0**，达到方差 ≤0.3、极差 ≤1 的目标。稳定性来自两层确定性校准：评分档位对齐（25/50/70/90）+ 5 次采样取中位；未校准时同一 provider 的原始方差曾为 19.84，说明 provider 并不真正保证 temperature=0 的确定性。报告见 [`reports/full-report.md`](orchestration/reports/full-report.md)、[`reports/consistency.md`](orchestration/reports/consistency.md)，评测说明见 [docs/EVALUATION.md](docs/EVALUATION.md)。

10% 人工抽检 3 例已生成，**3/3 已人工复核**（reviewer=zhongyue）。

**仍未完成 / 不能宣称：** 原 Spring AI provider 的真实模型回滚调用未执行；标准 Dockerfile 的 Docker Hub 在线构建仍受网络限制，当前链路使用本地/离线 override 完成。K8s、压测、夜间调度仍不在本次范围。

### 9. 结论

本次交付的是 LangGraph/MCP 灰度外壳，不是把整个 Java 项目重写。业务数据仍只有一个事实源；新链路有真实 MCP/SSE、真实沙箱判题、可回滚开关、确定性 smoke 门禁、真实模型 29/30 full、0.0 方差一致性、Redis TTL checkpointer，以及本地 override 的 6 容器全链路。评分稳定性通过档位校准与采样实现，不是把失败改写成通过；人工抽检已完成。

## 适合谁

- 正在准备技术岗校招、社招或转行的开发者。
- 想练“开口表达”，而不是继续堆选择题的人。
- 需要视频面试、代码笔试和复盘闭环的求职者。
- 想研究 Spring AI、数字人、Docker 沙箱和 AI 工程化的开发者。
- 需要组织小组练习、作业与同伴互评的老师和学习社群。

## 一起把它做得更好

如果这个项目对你有帮助：

- **Star**：让更多正在准备面试的人看到它。
- **Issue**：告诉我们你最想要的能力，或你遇到的真实问题。
- **PR**：新的题型、语言沙箱、提示词、界面和测试都欢迎。

提交代码前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。功能分支先进入 `feature/practice-interview`，验证通过后再合并主干。

## 项目来源与贡献边界

这个仓库站在一个已经存在的平台之上，所以必须把两件事分开：

| | 归谁 | 包含什么 |
|---|---|---|
| **上游平台** | 原作者 xgwangdl（[AI-Interview](https://github.com/xgwangdl/AI-Interview)） | Spring Boot 业务后端（面试会话、简历、题库、判题沙箱、配额、通知）、Vue 前端、数据库与迁移、鉴权与安全基线 |
| **本仓库改造** | ZhongYue | Python LangGraph 编排服务、MCP 工具契约、Supervisor 交接与上下文预算、评测体系（30 例 / full+consistency 双门禁）、灰度开关与部署文档 |

换句话说：**业务平台是既有的，我做的是编排层改造**——把原先写在 Java 里的一次性 follow-up / 评分调用，拆成独立的 Python 编排服务 + MCP 工具边界，并配上可回归的评测门禁。

完整清单（含目录、文件、取舍与被问到时怎么答）见 [docs/CONTRIBUTION-SCOPE.md](docs/CONTRIBUTION-SCOPE.md)。

> 历史说明：上游代码以单个导入提交进入本仓库，上游完整历史仍在原仓库；因此本仓库的 `git log` 不代表上游各功能的作者，贡献归属以 `docs/CONTRIBUTION-SCOPE.md` 为准。

## License

Apache License 2.0。

本项目基于 [xgwangdl/AI-Interview](https://github.com/xgwangdl/AI-Interview)（作者 xgwangdl）改造而来，上游与本仓库均以 Apache-2.0 发布；上游版权归原作者，本仓库的改动范围见上文「项目来源与贡献边界」。

---

> 面试是练出来的，不是背出来的。如果这个仓库能帮你更从容地走进下一场面试，点一个 Star，让下一个人也能找到它。

