# Light-Interview

> **项目定位**：本仓库是开源项目 [Light-Interview](https://github.com/xgwangdl/AI-Interview) 的**编排层改造分支**，不是从零实现的独立项目。上游是完整的 AI 面试训练平台，本仓库只改了模型决策部分的编排方式。

### 从岗位 JD 到真实开口回答的 AI 面试训练系统

把“我知道该怎么答”，练成“我真的答得出来”。

输入目标岗位、JD 和简历，完成一次可录制、可回放、可评分、可重练的模拟面试：录下真实回答 → 逐题转写与结构化反馈 → 回到视频时间点核对证据 → 改写重录并前后对比 → 薄弱题进入错题本与每日计划；代码题在 Docker 沙箱里真实运行 Java / Python / C++ / JavaScript / Go。

> **在线体验：<https://5aicv.cn>** · 无需安装，已启用 HTTPS，可直接使用麦克风和摄像头录制练习。

[![CI](https://github.com/lumikk3/AI-Interview-platform/actions/workflows/build.yml/badge.svg?branch=master)](https://github.com/lumikk3/AI-Interview-platform/actions/workflows/build.yml)
[![Java](https://img.shields.io/badge/Java-21-orange.svg)](https://adoptium.net/)
[![Spring AI](https://img.shields.io/badge/Spring_AI-1.1-6DB33F.svg)](https://spring.io/projects/spring-ai)
[![Vue](https://img.shields.io/badge/Vue-3.5-42B883.svg)](https://vuejs.org/)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

[在线体验](https://5aicv.cn) · [分工](#谁做了什么) · [平台能力](#平台能力上游既有实现) · [改造方案](#编排层改造方案本仓库新增) · [真实结果](#编排层改造真实运行结果) · [快速开始](#快速开始上游平台) · [使用手册](docs/USER-GUIDE.md) · [项目架构](docs/ARCHITECTURE.md)

<p align="center">
  <img src="docs/images/08-session-avatar-speaking.png" alt="Light-Interview 模拟面试界面" width="92%" />
</p>

<p align="center">
  <sub>真人形象数字人面试官 · 语音播报 · 音量驱动嘴型 · 逐题录制 · 可回放复盘</sub>
</p>

## 谁做了什么

| 归属 | 范围 | 位置 |
| --- | --- | --- |
| **上游平台**（原作者 xgwangdl） | Spring Boot 业务后端（面试会话、简历、题库、判题沙箱、配额、通知、报告）、Vue 前端、数据库 schema 与迁移、鉴权与安全基线 | `consumer/`、`common/`、`web/` |
| **本仓库改动**（ZhongYue） | Python LangGraph 编排服务、Java 侧 MCP Server 与灰度适配、Supervisor 与上下文预算、模型输出校验、Agent 行为评测体系、灰度开关、编排部署与文档 | `orchestration/`、`consumer/.../orchestration/`、`docker-compose*.yml`、`docs/ORCHESTRATION.md`、`docs/EVALUATION.md` |

- 业务数据与最终校验仍在 Java：Python 不复制题库、报告或简历库，也不新增第二套业务状态源。
- 前端 API、既有业务规则、数据库语义均未改动，因此可以随时关掉开关回滚到原实现。
- 逐文件清单与取舍见 [我的贡献范围](docs/CONTRIBUTION-SCOPE.md)。

## 平台能力（上游既有实现）

> 以下能力来自上游平台，用于说明项目全貌；本仓库没有重写这些业务逻辑，只在 follow-up 与评分两处调用点加了编排开关分支（开关关闭时行为与上游一致）。

```mermaid
flowchart LR
    A[岗位 / JD / 简历] --> B[AI 生成并自检题目]
    B --> C[视频面试 / 代码笔试]
    C --> D[转写与结构化评分]
    D --> E[逐题报告与视频证据]
    E --> F[错题本 / 今日训练 / 回答改写]
    F --> C
```

### 面试训练

- 界面支持简体中文、English、日本語；语言跟随账号保存在个人设置中。
- AI 根据目标岗位、JD 和简历生成题目，支持技术面、行为面、不同难度与面试官风格。
- 真人形象数字人播报问题；嘴型由音量驱动，不冒充音素级同步。
- 浏览器逐题录制，也可使用连续面试模式；每题可暂停、重录和回放。
- 追问根据回答质量决定是否继续，同一道题最多两轮。
- 报告覆盖相关性、完整度、专业性、STAR、逻辑、语速、停顿和口头禅等维度。

### 笔试与上机

- Monaco 网页 IDE，支持 Java、Python、C++、JavaScript、Go；五种题型：上机编程、SQL、编程填空、选择题、简答题。
- 代码在一次性 Docker 容器中运行：禁网、只读文件系统、限制 CPU / 内存 / 进程数与执行时间。
- AI 出题后先运行参考解生成预期输出；参考解跑不通的题不会发给用户。

### 成长与留存

- 求职目标对应公司、岗位、JD、面试日期和每日 3 题计划；低于 75 分的题进入错题本。
- 周报汇总计划完成率、维度变化与下一周建议；英语口语练习支持场景对话与四项复盘。
- 多角色学习小组、简历库上传解析 / 从零生成 / 按 JD 优化 / 导出 Markdown、Word、PDF。

### 产品与工程

- 账号注册、个人资料、主题色、字号与减弱动效；三套主题，桌面与手机均已适配。
- AI 调用额度按账号计数；分析任务持久化，可恢复、可重试，卡死任务会被回收。
- 录像默认保留 7 天，可随时删除；支持本地磁盘或 S3 兼容对象存储；大文件分片上传与断点续传。

### 演示

| 演示 | 时长 | 内容 |
| --- | ---: | --- |
| [产品总览](docs/demo-tour.mp4) | 26 秒 | 登录、训练总览、练习配置、笔试与报告 |
| [模拟面试](docs/demo-interview.mp4) | 14 秒 | 设备检测、数字人提问与逐题录制 |
| [复盘报告](docs/demo-report.mp4) | 16 秒 | 评分、转写、回答改写与示范回答 |

## 编排层改造：方案（本仓库新增）

把原先写在 Java 里的 `follow_up`（追问决策）与 `evaluate`（评分决策）两次一次性模型调用，拆成独立的 Python 编排服务 + MCP 工具边界：

```text
Vue → Java（不变）→ 内部 HTTP → Python LangGraph → MCP client → MCP server（Java）
```

### 1. 边界与开关

- Python 只负责这两个决策节点与本轮临时上下文、脱敏执行轨迹；出题、报告、错题本、题库、沙箱、持久化仍由 Java 负责。
- 与上游的唯一耦合点：`PracticeFollowUpService` / `AnalysisJobService` 组装上下文时多传 `ownerId / sessionId / answerId`，再由 `PythonOrchestratorAdapter` 决定走 Python 还是原 provider；业务规则未改。
- `PRACTICE_ORCHESTRATOR_ENABLED=false` 时 Spring 不创建 `PythonOrchestratorAdapter`，回落到原有 `SpringAiPracticeFollowUpProvider` / `SpringAiEvaluationProvider`，可按环境或批次灰度。
- `thread_id = session_id:turn_no`；checkpoint 只保存单轮临时图状态（默认 `InMemorySaver`，可切 `RedisTTLSaver` + `SETEX` TTL），不承担业务持久化。

### 2. 控制流与恢复

- 单 Supervisor 按 `operation` **规则路由**，路由不调用模型；`follow_up → interviewer`、`evaluate → judge`。
- 节点间只传结构化 payload（`InterviewerPayload` / `JudgePayload`），不传完整聊天记录。
- 图是固定 DAG（`load_context → plan_tools → retrieve → followup → evaluate → emit`），没有环，**不设步数预算**；真正的边界是分层超时与 4200 token 上下文。
- 只有显式 `useInterrupt=true` 且回答为空时 `load_context` 挂起；`POST /v1/decisions/{thread_id}/resume` 用 `Command(resume=answer)` 恢复，已执行节点不重复执行。

### 3. MCP 工具与作用域

| 工具 | 约束 |
| --- | --- |
| `search_question_bank` | 最多 5 条，题干 ≤300 字，每条要点 ≤3 条 |
| `run_code_judge` | 唯一有副作用的工具；沙箱租约 + 1.5 秒硬超时；stdout/stderr/compileOutput 裁剪 |
| `search_resume_chunks` | owner 隔离，最多 3 段，每段 ≤600 字 |

- 契约 dump 在 [docs/tools.json](docs/tools.json)，CI 校验工具名、参数类型与 required，不只比名称。
- `owner_id` 永远取请求方给定值并覆盖模型输出；`resume_name` 与请求不一致时该次调用被拒。
- `plan_tools` 是唯一模型决策点，默认 `static` 规则；模型可选工具的白名单里**没有** `run_code_judge`。

### 4. 上下文预算

- 4200 token 总预算：system 800、JD 400、历史 1200、检索 800、答案 600、输出预留 400。
- 检索结果在 `retrieve` 节点就计入预算，不再绕过预算；超限按 **检索 → 历史 → 答案** 顺序确定性裁剪。
- 响应返回 `context` 报告（各区域 token、`degradedFields`、`withinBudget`），不返回业务原文。

### 5. 校验、降级与超时

- 模型输出走 `Schema → 规则 → 一致性` 三层校验，失败最多 repair 1 次；仍不通过则确定性降级，由 Java 侧**上游既有**的 `EvaluationResultValidator` 兜底（未改其规则）。
- 超时逐层递减：Java 外层 5 秒（默认读超时 3.5 秒）→ Python 编排 3.5 秒 → LLM 3 秒 → MCP 工具 1.5 秒。
- MCP 不可达或 LLM 未配置时，图走确定性 fallback 并返回可用结果；多个降级原因合并上报，不互相覆盖。
- `trace` 记录 `step / agent / tool / latencyMs / tokenEstimate / digest`，只存摘要，可回放排查。

### 6. 评测体系

- 30 例行为评测集（6 类 × 5 例，来自 10 个岗位 / 题目场景），每例做 Schema、规则、LLM-as-judge 三层断言。
- `smoke` 固定 8 例、确定性图路径，低于 90% 非零退出；`full` 需要真实生成模型与独立 judge；`consistency` 同一回答跑 5 次评分。
- 人工抽检 3 例，样本带 `caseDigest`，用例内容一改旧复核自动失效。
- 消融（每次只改一个变量）、故障降级矩阵、长上下文裁剪各有独立脚本与测试。

## 编排层改造：真实运行结果

数据来自 `orchestration/reports/` 下的真实运行报告（生成模型 `deepseek-v4.1-flash`，judge `mimo-v2.6-flash`，不同源）：

| 指标 | 结果 | 出处 |
| --- | --- | --- |
| 行为评测 full（v3 数据集） | **30/30（100%）**，90% 门禁通过 | [full-report.md](orchestration/reports/full-report.md) |
| 历史轮次（留档，未删除） | v1 16/30（53.33%，未过门禁）→ v2 29/30（96.67%）→ v3 30/30 | [full-report-v2.md](orchestration/reports/full-report-v2.md)、[EVALUATION](docs/EVALUATION.md) |
| 评分一致性（同一回答 5 次） | 均值 25.0，方差 **0.0**（目标 ≤0.3），极差 **0.0**（目标 ≤1） | [consistency.md](orchestration/reports/consistency.md) |
| 人工抽检 | 3/3 已复核 | `orchestration/reports/human-review.jsonl` |
| 工具契约校验 | `status=ok`（名称 / 类型 / required，CI 执行） | [tools.json](docs/tools.json) |
| 编排层测试 | 87 passed（含长上下文与故障矩阵） | `cd orchestration && uv run pytest -q` |
| 消融（每次只改一个变量） | baseline 30/30；关追问闸门 24/30（80%），掉分集中在「不该追问 / 超纲」；关 repair、关预算仍 30/30（这批短用例压不出差异）；模型选工具 30/30 但工具调用 0.33→0.63 次/例、p50 +4.2s，属纯成本 | [ab-baseline.md](orchestration/reports/ab-baseline.md) |
| 故障降级 | MCP 丢 / LLM 丢 / 输出非法 / 工具选择失败 4 类，7 passed | [degrade-matrix.md](orchestration/reports/degrade-matrix.md) |

**未做 / 不能宣称：** 与「原 Java provider」的 A/B 对照需要 Java 侧真实模型凭证，目前记为 `not_run`；可证明的是「改造后可回退、可降级、每层作用可量化」，不是「改造后更准」。失败轮次与 `not_run` 都保留在仓库里，没有改写成通过率。

## 快速开始（上游平台）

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

Windows PowerShell 把 `cp` 换成 `Copy-Item .env.example .env`。启动后打开 <http://localhost:5173>，演示账号 `smoke / 123456`。更完整的启动与排错见 [本地启动手顺](docs/LOCAL-STARTUP.md)。

### 完整 Docker（打开 8080）

```bash
docker compose --profile full up -d --build
```

入口由 nginx 提供，与本机 Vite 的 `5173` 是两个不同端口。`.env` 中至少设置：

```dotenv
AUTH_TOKEN_SECRET=换成一个仅本地使用的长字符串
Ali_API_KEY=你的百炼 API Key
```

没有 API Key 时，用 `stub` 转写与评分先跑通界面：

```dotenv
Ali_API_KEY=local-placeholder
PRACTICE_ASR_PROVIDER=stub
PRACTICE_EVALUATION_PROVIDER=stub
```

代码沙箱默认关闭（会在本机执行任意用户代码）：只在自己可控的机器上设置 `CODE_RUNNER_ENABLED=true`。完整环境变量见 [部署说明](docs/DEPLOYMENT.md)。

## 技术栈

| 层 | 上游既有 | 本仓库新增 |
| --- | --- | --- |
| 后端 | Java 21 · Spring Boot 3.4 · Spring AI 1.1 · Spring AI Alibaba | — |
| 编排 | — | Python 3.11+ · FastAPI · LangGraph · MCP |
| 前端 | Vue 3.5 · Vite 6 · Element Plus · Pinia · Monaco Editor | — |
| 数据 | PostgreSQL 16 + pgvector · Redis 7 · Flyway | 单轮临时 checkpoint（Redis `SETEX` TTL） |
| 媒体 | MediaRecorder · ffmpeg · Paraformer ASR · Sambert TTS | — |
| 执行 | Docker 隔离沙箱 · SQLite · 5 种编程语言 | — |
| 运维 | Actuator · Prometheus · 额度护栏 · 重试与死信队列 | 编排灰度开关 · 分层超时 · trace 回放 |

## 目录结构

```text
consumer/       [上游] Spring Boot 后端、AI 能力、判题沙箱、数据库迁移
common/         [上游] 统一响应、异常、JWT 与共享工具
web/            [上游] Vue 3 前端与 Monaco 代码编辑器
orchestration/  [新增] Python LangGraph 编排服务、MCP client、评测用例与报告
scripts/        [上游] 冒烟测试、端到端验证与素材处理脚本
docs/           [混合] 上游使用手册/架构/部署 + 新增编排与评测文档
```

## 测试与 CI

```bash
# 上游平台
mvn -B clean package                    # 后端测试
npm --prefix web test                   # 前端单测
pwsh scripts/smoke-test.ps1 -Name smoke -Code 123456

# 编排层
cd orchestration
uv run pytest -q                        # 87 passed
uv run python verify_tools_contract.py  # 工具契约
uv run python evaluate.py --mode smoke  # 确定性门禁
uv run python evaluate.py --mode full   # 需要真实模型与 judge 凭证
```

CI 执行前后端测试、数据库 / S3 集成、浏览器认证冒烟、Docker 沙箱判题，以及编排层 pytest + ruff + 契约校验 + smoke；`full` 在 CI 无凭证时输出 `not_run`，不伪造通过率。

## 文档

| 文档 | 内容 | 归属 |
| --- | --- | --- |
| [使用手册](docs/USER-GUIDE.md) | 各功能使用步骤与截图 | 上游 |
| [项目架构](docs/ARCHITECTURE.md) | 模块划分、数据流与关键实现 | 上游 |
| [部署说明](docs/DEPLOYMENT.md) | 环境变量、存储模式与对象存储切换 | 上游 + 编排 |
| [本地启动手顺](docs/LOCAL-STARTUP.md) | Windows 本机启动、重启与排错 | 上游 |
| [编排架构](docs/ORCHESTRATION.md) | 图、MCP 工具、Supervisor 与降级 | 本仓库新增 |
| [评测说明](docs/EVALUATION.md) | 用例设计、门禁、消融与复现命令 | 本仓库新增 |
| [贡献范围](docs/CONTRIBUTION-SCOPE.md) | 上游与本仓库改动的分界 | 本仓库新增 |
| [安全策略](SECURITY.md) | 漏洞报告与安全基线 | 上游 |

## 项目来源

上游平台由原作者 xgwangdl 实现，本仓库的改动集中在编排层。上游代码以单个导入提交进入本仓库，因此 `git log` 不代表上游各功能的作者；贡献归属与逐文件清单见 [docs/CONTRIBUTION-SCOPE.md](docs/CONTRIBUTION-SCOPE.md)。

## License

Apache License 2.0。本项目基于 [xgwangdl/AI-Interview](https://github.com/xgwangdl/AI-Interview) 改造，上游与本仓库均以 Apache-2.0 发布，上游版权归原作者。

---

> 面试是练出来的，不是背出来的。如果这个仓库对你有帮助，点一个 Star，让下一个人也能找到它。