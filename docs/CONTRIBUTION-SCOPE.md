# 我的贡献范围与改造边界

本文件用于把「上游既有平台」和「本仓库的改造」分开写清楚。面试、答辩、代码评审时可以直接按这一页讲，不需要为上游平台的细节背书。

## 一句话定位

> 在既有面试训练平台 Light-Interview（Java/Spring Boot + Vue，原作者 xgwangdl，Apache-2.0）的基础上，负责**编排层改造**：把原本写在 Java 里的一次性 follow-up / 评分调用，换成 Python LangGraph 编排服务 + MCP 工具契约，并配套建立评测体系与灰度回退。

- 上游仓库：<https://github.com/xgwangdl/AI-Interview>
- 本仓库：<https://github.com/lumikk3/AI-Interview-platform>
- 许可：上游 Apache-2.0，本仓库同样以 Apache-2.0 发布；上游版权归原作者

## 我负责的部分（本仓库新增）

| 模块 | 目录 / 文件 | 做了什么 |
|---|---|---|
| Python 编排服务 | `orchestration/` | LangGraph 图编排，承接 `follow_up` / `evaluate` 两类决策；checkpoint 与 trace；MCP 客户端调用 Java 工具 |
| MCP 工具契约 | `consumer/.../orchestration/JavaMcpTools*.java` | 把题库检索、代码判题、简历检索暴露为 MCP 工具；owner 隔离、结果裁剪、判题租约与硬超时 |
| Java 侧适配 | `PythonOrchestratorAdapter` 等 | 灰度开关控制：开关打开走 Python 编排，关闭时 bean 不存在、回退到既有 provider；在 `PracticeFollowUpService` / `AnalysisJobService` 两处调用点补 owner/session 入参与开关分支，不改业务规则 |
| Supervisor 交接 | `orchestration/` | 类型化 handoff、`shouldFollowUp` / `citeSpan`、上下文预算（约 4200 token 的检索预算）、三层记忆 |
| 评测体系 | `orchestration/` + `docs/` | 30 例评测集、独立 judge、full 与 consistency 双门禁、评分校准与采样、可独立运行的评测 CLI |
| 部署与文档 | `docker-compose*.yml`、`.env.orchestration.example`、Redis TTL checkpointer、`docs/` | 离线全栈 compose、受限网络下的本地覆盖、编排与评测文档 |

## 不属于我的部分（上游平台既有实现）

- Spring Boot 业务后端：面试会话、简历解析与改写、题库与出题、代码判题沙箱、计费与配额、通知、错题本、每日计划等业务域
- Vue 前端页面与交互
- 数据库 schema、迁移脚本
- 鉴权、限流、安全基线等平台基础设施

这些部分的实现细节不是我的工作产出；评审时如果被问到，正确回答是「这属于上游平台，我在它之上做编排层改造」。

补充边界：我只在 follow-up 与评分两个调用点加了编排接入（多传 `ownerId / sessionId / answerId` + 开关分支），没有改写业务规则或数据模型；最终结果校验沿用上游既有的 `EvaluationResultValidator`。

## 仓库与历史说明

- 上游完整提交历史保留在 <https://github.com/xgwangdl/AI-Interview>。
- 本仓库导入上游代码时做了压缩：上游代码以单个导入提交进入本仓库，之后是在此基础上的改造提交。
- 因此本仓库的 `git log` 不能用来判断上游各功能的作者；**贡献归属以本文件为准**。

## 可核验的评测结论（含失败记录）

评测不是只有好看的数：早期真实全量跑分 **full 16/30（53.33%，门禁未通过）**，修复标注与评分口径后 **v2 29/30（96.67%）**，换成 10 个岗位/题目的 v3 数据集后 **full 30/30（100%，门禁通过）**，consistency 方差 0.0。三轮报告都保留在 `orchestration/reports/`，没有删掉失败轮。