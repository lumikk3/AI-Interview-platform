# Light-Interview

> **项目定位**：本仓库是开源项目 [Light-Interview](https://github.com/xgwangdl/AI-Interview) 的**编排层改造分支**，不是从零实现的独立项目。
>
> 上游的 Spring Boot 业务后端（面试会话、简历、题库、判题沙箱、配额、通知）、Vue 前端、数据库迁移与鉴权基线由原作者 xgwangdl 实现；本仓库作者 ZhongYue 负责 Python LangGraph 编排服务与 MCP 契约、Supervisor 交接、评测体系、灰度开关与部署文档。完整边界见 [我的贡献范围](docs/CONTRIBUTION-SCOPE.md)。

### 从岗位 JD 到真实开口回答的 AI 面试训练系统

把“我知道该怎么答”，练成“我真的答得出来”。

输入目标岗位、JD 和简历，完成一次可录制、可回放、可评分、可重练的模拟面试：

- 录下真实回答，生成逐题转写和结构化反馈；
- 回到视频时间点核对回答证据，而不是看一段无法验证的 AI 评语；
- 对低分回答做改写、重录和前后对比；
- 把薄弱题目放进错题本和每日训练计划；
- 用 Docker 隔离沙箱真实运行 Java、Python、C++、JavaScript、Go 代码题。

适合准备校招、社招、转岗和技术晋升面试的开发者。

> **在线体验：<https://5aicv.cn>** · 无需安装，已启用 HTTPS，可直接使用麦克风和摄像头录制练习。

[![CI](https://github.com/lumikk3/AI-Interview-platform/actions/workflows/build.yml/badge.svg?branch=master)](https://github.com/lumikk3/AI-Interview-platform/actions/workflows/build.yml)
[![Java](https://img.shields.io/badge/Java-21-orange.svg)](https://adoptium.net/)
[![Spring AI](https://img.shields.io/badge/Spring_AI-1.1-6DB33F.svg)](https://spring.io/projects/spring-ai)
[![Vue](https://img.shields.io/badge/Vue-3.5-42B883.svg)](https://vuejs.org/)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

[在线体验](https://5aicv.cn) · [快速开始](#快速开始) · [演示](#演示) · [核心能力](#核心能力) · [编排层改造](#编排层改造) · [使用手册](docs/USER-GUIDE.md) · [项目架构](docs/ARCHITECTURE.md) · [安全策略](SECURITY.md)

<p align="center">
  <img src="docs/images/08-session-avatar-speaking.png" alt="Light-Interview 模拟面试界面" width="92%" />
</p>

<p align="center">
  <sub>真人形象数字人面试官 · 语音播报 · 音量驱动嘴型 · 逐题录制 · 可回放复盘</sub>
</p>

## 演示

| 演示 | 时长 | 内容 |
| --- | ---: | --- |
| [产品总览](docs/demo-tour.mp4) | 26 秒 | 登录、训练总览、练习配置、笔试与报告 |
| [模拟面试](docs/demo-interview.mp4) | 14 秒 | 设备检测、数字人提问与逐题录制 |
| [复盘报告](docs/demo-report.mp4) | 16 秒 | 评分、转写、回答改写与示范回答 |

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

和多数“对话框式 AI 面试”相比，这里每个结论都能回到录像证据，每个薄弱点都有下一步动作。

## 核心能力

### 面试训练

- 界面支持简体中文、English、日本語；语言跟随账号保存在个人设置中。
- AI 根据目标岗位、JD 和简历生成题目，支持技术面、行为面、不同难度与面试官风格。
- 真人形象数字人播报问题，覆盖提问、聆听、录制、追问等状态；嘴型由音量驱动，不冒充音素级同步。
- 浏览器逐题录制，也可使用连续面试模式；每题可暂停、重录和回放。
- 追问根据回答质量决定是否继续，同一道题最多两轮，避免机械式固定流程。
- 报告覆盖内容相关性、完整度、专业性、STAR、逻辑、语速、停顿和口头禅等维度。
- 转写可人工校正后单题重评；回答可 AI 改写、照着重录，并保留旧版本做前后对比。

### 笔试与上机

- Monaco 网页 IDE，支持 Java、Python、C++、JavaScript、Go。
- 五种题型：上机编程、SQL、编程填空、选择题、简答题。
- 代码在一次性 Docker 容器中运行：禁网、只读文件系统、限制 CPU / 内存 / 进程数与执行时间。
- AI 出题后先运行参考解生成预期输出；参考解跑不通的题不会发给用户。
- 隐藏用例只显示“第 N 个用例未通过”，保留反馈又不泄露答案。

### 成长与留存

- 一个求职目标对应公司、岗位、JD、面试日期和每日 3 题计划。
- 低于 75 分的题进入错题本，可一键重练到过线。
- 周报汇总计划完成率、维度变化、最佳进步和下一周建议。
- 英语口语练习：场景对话、即时纠错、四项复盘，支持纯手打降级。
- 多角色学习小组：助教布置作业、查看完成看板；学员求助、匿名互评。
- 简历库支持上传解析、从零生成、按 JD 优化，并导出 Markdown / Word / PDF。

### 产品与工程

- 账号注册、个人资料、主题色、字号与减弱动效设置；三套主题，桌面与手机布局均已适配。
- AI 调用额度按账号计数；分析任务持久化，可恢复、可重试，卡死任务会被回收。
- 录像默认保留 7 天，可随时删除；支持本地磁盘或 S3 兼容对象存储。
- 大文件分片上传与断点续传；分析与媒体接口均有归属校验。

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

Windows PowerShell 把 `cp` 换成 `Copy-Item .env.example .env`。启动后打开 <http://localhost:5173>，演示账号 `smoke / 123456`。

更完整的 Windows 启动、重启、停止与排错步骤见 [本地启动手顺](docs/LOCAL-STARTUP.md)。

### 完整 Docker（打开 8080）

```bash
docker compose --profile full up -d --build
```

入口由 nginx 提供，打开 <http://localhost:8080>；它与本机 Vite 的 `5173` 是两个不同端口。`.env` 中至少设置：

```dotenv
AUTH_TOKEN_SECRET=换成一个仅本地使用的长字符串
Ali_API_KEY=你的百炼 API Key
```

### 没有 API Key 时

用 `stub` 转写与评分先跑通完整界面：

```dotenv
Ali_API_KEY=local-placeholder
PRACTICE_ASR_PROVIDER=stub
PRACTICE_EVALUATION_PROVIDER=stub
```

代码沙箱默认关闭（它会在本机执行任意用户代码）：只在自己可控的机器上设置 `CODE_RUNNER_ENABLED=true`。完整环境变量见 [部署说明](docs/DEPLOYMENT.md)。

## 技术栈

| 层 | 实现 |
| --- | --- |
| 后端 | Java 21 · Spring Boot 3.4 · Spring AI 1.1 · Spring AI Alibaba |
| 前端 | Vue 3.5 · Vite 6 · Element Plus · Pinia · Monaco Editor |
| 编排 | Python 3.11+ · LangGraph · MCP（client / server 同契约） |
| 数据 | PostgreSQL 16 + pgvector · Redis 7 · Flyway |
| 媒体 | MediaRecorder · ffmpeg · Paraformer ASR · Sambert TTS |
| 执行 | Docker 隔离沙箱 · SQLite · 5 种编程语言 |
| 运维 | Actuator · Prometheus · 额度护栏 · 重试与死信队列 |

## 编排层改造

本仓库的主要改动是把原先写在 Java 里的一次性追问与评分调用，拆成独立的 Python 编排服务 + MCP 工具边界：

```text
Vue → Java（不变）→ 内部 HTTP → Python LangGraph → MCP client → MCP server（Java）
```

- **边界**：只迁 `follow_up`（追问决策）与 `evaluate`（评分决策）两个节点；出题、报告、错题本、题库、沙箱和持久化仍由 Java 负责，业务事实只有一个来源。
- **可回滚**：`PRACTICE_ORCHESTRATOR_ENABLED=false` 时完全不创建 Python adapter，回落到原有 Spring AI 实现；前端接口不变，可按账号、环境或灰度批次切换。
- **MCP 契约**：Java 暴露 `search_question_bank`、`run_code_judge`、`search_resume_chunks` 三个工具，Python 使用相同工具名与参数名，CI 校验契约 dump（[docs/tools.json](docs/tools.json)）。
- **上下文工程**：4200 token 总预算按 `检索 → 历史 → 答案` 确定性裁剪，响应返回各区域 token 与实际降级字段。
- **超时与降级**：Java 5s → Python 3.5s → LLM 3s → MCP 1.5s 逐层收紧；MCP 或 LLM 不可用时仍返回可用决策，`degraded` 原因合并上报。
- **评测门禁**：30 例（6 类 × 5）三层断言 + 90% 通过率门禁；真实模型 full 通过 29/30，同一回答 5 次采样评分方差 0.0。

架构与取舍见 [docs/ORCHESTRATION.md](docs/ORCHESTRATION.md)，评测口径与复现命令见 [docs/EVALUATION.md](docs/EVALUATION.md)。

## 目录结构

```text
consumer/       Spring Boot 后端、AI 能力、判题沙箱、数据库迁移
common/         统一响应、异常、JWT 与共享工具
web/            Vue 3 前端与 Monaco 代码编辑器
orchestration/  Python LangGraph 编排服务、MCP client、评测用例与报告
scripts/        冒烟测试、端到端验证与素材处理脚本
docs/           使用手册、架构、部署、编排与评测文档
```

## 测试与 CI

```bash
mvn -B clean package                    # 后端测试
npm --prefix web test                   # 前端单测
npm --prefix web run build              # 生产构建
pwsh scripts/smoke-test.ps1 -Name smoke -Code 123456   # HTTP 冒烟
cd orchestration && uv run pytest -q    # 编排服务测试
```

CI 额外执行数据库 / S3 集成测试、浏览器认证冒烟与 Docker 沙箱判题测试。常见失败原因和验证命令见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 文档

| 文档 | 内容 |
| --- | --- |
| [使用手册](docs/USER-GUIDE.md) | 各功能的使用步骤与截图 |
| [项目架构](docs/ARCHITECTURE.md) | 模块划分、数据流与关键实现 |
| [部署说明](docs/DEPLOYMENT.md) | 环境变量、存储模式与对象存储切换 |
| [本地启动手顺](docs/LOCAL-STARTUP.md) | Windows 本机启动、重启与排错 |
| [编排架构](docs/ORCHESTRATION.md) | LangGraph 图、MCP 工具与 Supervisor 交接 |
| [评测说明](docs/EVALUATION.md) | 用例设计、门禁与复现命令 |
| [贡献范围](docs/CONTRIBUTION-SCOPE.md) | 上游与本仓库改动的分界 |
| [安全策略](SECURITY.md) | 漏洞报告与安全基线 |

## 项目来源

上游平台由原作者 xgwangdl 实现，本仓库的改动集中在编排层；上游代码以单个导入提交进入本仓库，因此 `git log` 不代表上游各功能的作者。贡献归属与逐文件清单见 [docs/CONTRIBUTION-SCOPE.md](docs/CONTRIBUTION-SCOPE.md)。

## License

Apache License 2.0。本项目基于 [xgwangdl/AI-Interview](https://github.com/xgwangdl/AI-Interview) 改造，上游与本仓库均以 Apache-2.0 发布，上游版权归原作者。

---

> 面试是练出来的，不是背出来的。如果这个仓库对你有帮助，点一个 Star，让下一个人也能找到它。