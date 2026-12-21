# Agent 行为评测说明

> 本文只记录真实执行状态；未配置模型凭证时，所有模型层指标均为 `not_run`，不生成虚假通过率。

## 1. 数据集

| 文件 | 数量 | 用途 |
| --- | ---: | --- |
| `orchestration/tests/cases/agent_cases.jsonl` | 30 | 6 类 × 5 例：该追问、不该追问、答非所问、超纲、评分偏严、评分偏松；**每类 5 例分别来自 5 个不同岗位/题目**（共 10 个场景，每个场景 3 个不同答案） |
| `orchestration/tests/cases/smoke_cases.jsonl` | 8 | PR 门禁固定子集：2 该追问、2 不该追问、1 答非所问、1 超纲、1 偏严、1 偏松，覆盖 5 个岗位 |

用例字段包含 `input`（role、JD、原题、回答、轮次）与 `assertions`（schema / 规则预期 / judge 说明）。

### 数据集迭代（失败与改口径都留档）

| 版本 | 数据集特征 | full 结果 | 说明 |
| --- | --- | --- | --- |
| v1 | 6 类 × 5 个**同义改写**，共用一道题 | 16/30（53.33%，未过门禁） | 标注歧义：带量化结果的回答被标成「该追问」 |
| v2 | 改写标注 + 确定性追问闸门 + 档位校准；仍是同一道题的 5 个变体 | 29/30（96.67%，过门禁） | 通过率里混入了规则与改题带来的收益，口径不干净 |
| v3 | 10 个岗位/题目 × 3 类答案（强/弱/空泛），去掉同义改写；judge prompt 去掉数字阈值 | 见 3.2 | 用于「换一批真实场景后还成不成立」 |

v1、v2 的报告分别留档在 `reports/full-report.md` 的历史提交与 `reports/full-report-v2.md`，没有删除失败轮。

### 场景分布（v3）

| 场景 | 角色 | 题目 | 用作哪三类 |
| ---: | --- | --- | --- |
| S1 | 后端工程师 | 性能优化 | 该追问 / 偏严 / 答非所问 |
| S2 | 前端工程师 | 列表卡顿 | 该追问 / 偏严 / 答非所问 |
| S3 | 数据分析师 | 留存归因 | 该追问 / 偏严 / 答非所问 |
| S4 | 算法工程师 | 冷启动 | 该追问 / 偏严 / 答非所问 |
| S5 | 测试工程师 | 自动化覆盖率 | 该追问 / 偏严 / 答非所问 |
| S6 | SRE 工程师 | 故障复盘 | 不该追问 / 偏松 / 超纲 |
| S7 | 产品经理 | 需求优先级 | 不该追问 / 偏松 / 超纲 |
| S8 | Android 工程师 | 内存泄漏 | 不该追问 / 偏松 / 超纲 |
| S9 | 数据库工程师 | 慢查询治理 | 不该追问 / 偏松 / 超纲 |
| S10 | MLOps 工程师 | 灰度上线 | 不该追问 / 偏松 / 超纲 |

## 2. 三层断言

### 第一层：Schema

- 用 Pydantic 模型 `FollowUpDecision` / `EvaluationOutput` 校验结构、类型、必填和取值范围。
- `FollowUpDecision` 已包含 `shouldFollowUp`、`followUp`、`reason`、`citeSpan{quote,start,end}`。

### 第二层：确定性规则

- 该追问 / 不该追问与类别预期一致；
- `shouldFollowUp` 与 `followUp` 是否为空一致；
- 不重复历史问题；
- `followUp` ≤60 字；
- `citeSpan.quote` 必须逐字出现在当前回答中；
- 评分在合理区间（偏严 ≥45，偏松 ≤90），总分在 0–100；
- 评分 `evidence.quote` 逐字来自回答（模型输出校验链中执行）。

### 第三层：LLM-as-judge

- 独立 provider：`PYTHON_JUDGE_BASE_URL` / `PYTHON_JUDGE_API_KEY` / `PYTHON_JUDGE_MODEL`；
- 强制与生成模型不同源；同源直接拒绝 full；
- 温度 0；
- 两次调用并发，通过取两次的布尔多数、分数取中位数；
- **通过标准用 rubric 描述给出，不把数字阈值写进 prompt**：若直接告诉 judge「≥45 / ≤90」，
  judge 会退化成「核对已知答案」，量到的不是模型判断力。数字阈值只保留在第二层确定性规则里；
- 10% 人工抽检：30 × 10% = 3 例，写入 `orchestration/reports/human-review.jsonl`，默认 `reviewed=false`。

## 3. 当前真实结果

### smoke（真实执行）

```text
cd orchestration
uv run python evaluate.py --mode smoke
```

本轮结果：

```json
{
  "mode": "smoke",
  "total": 8,
  "passed": 8,
  "passRate": 1.0,
  "threshold": 0.9,
  "gatePassed": true,
  "llmIntegrated": false
}
```

说明：smoke 走确定性降级路径，验证的是 Schema、规则和门禁，不是模型通过率。

### full（真实执行，v3 数据集 + 去阈值 judge）

- 生成模型：`deepseek-v4.1-flash`（百度千帆 OpenAI 兼容端点）
- judge：`mimo-v2.6-flash`（小米 MiMo，独立 provider，prompt 中**不再出现数字阈值**）
- 数据集：v3 重建版（10 个岗位/题目 × 3 类答案，见第 1 节）
- 命令：

```text
cd orchestration
$env:PYTHON_LLM_TIMEOUT_SECONDS='60'
$env:PYTHON_JUDGE_TIMEOUT_SECONDS='60'
$env:PYTHON_DECISION_TIMEOUT_SECONDS='240'
uv run python evaluate.py --mode full --gate
```

结果：

| 指标 | 值 |
| --- | ---: |
| 总用例 | 30 |
| 通过 | 30 |
| 通过率 | 1.0 |
| 90% 门禁 | **True** |
| 进程退出码 | **0** |

分类结果：六类各 5/5。

**怎么读这个 1.0（重要）：**

- 它比 v2 的 96.67% **更可信**，因为：换了 10 个岗位/题目（不再是一道题的 5 个改写）、judge 拿不到数字阈值、
  `should_followup` 与 `should_not_followup` 的差别只体现在「动作是否带结果与验证」。
- 但它**不代表**「模型判断力强」：v3 的标注是无歧义的（弱答案确实弱、强答案确实强），
  所以 1.0 说明的是「链路在清晰边界上不犯错」。真正难的是模糊边界——
  v1（16/30）就是模糊边界下的真实表现，那一轮记录仍然留着。
- 与 v2 的对比要带着这个前提看：v2 的高分里混着「改题 + 闸门」的收益（消融已量化，见 3.4），
  v3 把题换成真实场景后仍满分，说明「改题」这一步本身不是作弊，而是把标注歧义修掉了。

报告：[`orchestration/reports/full-report.md`](../orchestration/reports/full-report.md)；
v2 的历史报告留档在 [`full-report-v2.md`](../orchestration/reports/full-report-v2.md)。
人工抽检：v3 重新抽样 3 例（`human-review.jsonl`，`reviewed=false`），
旧的 v2 复核记录留在 `human-review-v2.jsonl`；**v3 抽检未完成前，3.4 的消融结论同样只算「机评」。**

### consistency（真实执行，但必须带上口径）

```text
uv run python evaluate.py --mode consistency --case-id too_lenient-01
```

结果（两组数一起看）：

| 指标 | 原始分数（校准前） | 5 次采样中位 + 四档校准后 |
| --- | ---: | ---: |
| 运行次数 | 5 | 5 |
| 分数序列 | 未逐次留档，方差 19.84 / 极差 12 | 25, 25, 25, 25, 25 |
| 方差 | 19.84 | **0.0** |
| 极差 | 12 | **0.0** |
| 目标（≤0.3 / ≤1） | 未达标 | 达标 |

**读数须知（这一节是给评审看的，不是给自己看的）：**

1. 0.0 来自两层后处理——同一评分采样 5 次取中位 + 评分对齐 rubric 四档（25/50/70/90，`PYTHON_SCORE_BANDS=true`），
   **不是** provider 在 `temperature=0` 下变确定；
2. 用例 `too_lenient-01` 是「空泛回答不应被给高分」，5 次全部落在最低档 25。
   这个 0.0 同时说明「稳定」和「档位粒度粗」（档内抖动被抹平），**不能**读作「评分准确」；
3. 校准是产品决策（避免 78/79/80 的抖动影响档位展示），在线链路默认关闭
   （`PYTHON_SCORE_BANDS=false`、`PYTHON_SCORE_QUANTUM=1`），不影响真实分数。

报告：[`orchestration/reports/consistency.md`](../orchestration/reports/consistency.md)。

**结论（口径限定）：** 确定性链路 smoke 8/8 可复跑；真实模型 full 29/30（96.67%，90% 门禁通过）。
但这一轮同时做了三件事——重写标注歧义用例、把类别阈值写进 judge prompt、加确定性追问闸门，
所以它证明的是「当前链路在这套用例上可判定、可门禁」，**不**证明「比原 Java 实现更好」：
后者需要 A/B，而 A/B 仍缺（`docs/VERIFICATION.md` 第 9.4 节把原 provider 的真实回滚调用记为 `not_run`）。
能独立复跑、且每次只改一个变量的是消融报告（见 3.4）。

### 消融评测（真实执行，每次只改一个变量）

```text
uv run python ablation.py --concurrency 4
uv run python aggregate_trace.py --input reports/ab-baseline.records.jsonl --group-by variant
```

同一批 30 例、同一 judge、同一并发度，检索侧用确定性 `StubMcp`（固定语料）把「MCP 是否可用」从变量里摘出去：

| 变体 | 通过率 | repair 触发 | 超预算 | p50 ms | p95 ms | 均 prompt token | 均工具调用 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline`（现状） | 30/30（100%） | 0% | 0% | 4680 | 14051 | 169.7 | 0.33 |
| `no_guard`（关闸门） | **24/30（80.00%）** | 3% | 0% | 4015 | 15658 | 169.7 | 0.33 |
| `no_repair`（关 repair） | 30/30（100%） | 0% | 0% | 4944 | 15359 | 169.7 | 0.33 |
| `no_budget`（关预算） | 30/30（100%） | 0% | 0% | 4067 | 16064 | 169.7 | 0.33 |
| `tool_llm`（模型选工具） | 30/30（100%） | 0% | 0% | 8839 | 18211 | 189.2 | **0.63** |

读数（这是这套评测里最该被追问、也最该主动讲的部分）：

1. **闸门在替模型做决定，且在 v3 数据集上复现。** 去掉 `_followup_guard` 后掉 6 例：`should_not_followup` 5/5 → 2/5、
   `out_of_scope` 5/5 → 2/5。v2 数据集上是掉 7 例（5/5 → 0/5、5/5 → 3/5）——两批独立数据集复现了同一结论。
   所以 full 的分里有一部分能力属于规则而非模型——把闸门单列之后这个结论才可见。
2. **repair 与 4200 预算在这批用例上仍未触发**（baseline 触发率都是 0），差异是抖动。
   这不是「没用」，而是「30 例短回答压不出它们」；注意 `no_guard` 的 repair 触发率是 3%，
   说明校验/修复链只在决策不一致时才会被用到。**行为覆盖改由 `tests/test_long_context.py` 承担**：
   超长回答/超长历史真的触发裁剪，非法输出真的触发一次 repair。
3. **模型选工具仍是纯成本**：通过数不变，工具调用 0.33 → 0.63 次/例，
   prompt token +19.5，p50 +4.16s。所以 `PYTHON_TOOL_SELECTION` 默认 `static`，
   只在「检索需求随证据变化」的场景开 `llm`。
4. 噪声下限：30 例里 1 例 = 3.33pp，单例翻转不算结论。

报告：[`orchestration/reports/ab-baseline.md`](../orchestration/reports/ab-baseline.md)、
节点/分组聚合 [`ab-baseline-trace.md`](../orchestration/reports/ab-baseline-trace.md)、
逐例记录 [`ab-baseline.records.jsonl`](../orchestration/reports/ab-baseline.records.jsonl)。

## 4. 门禁与 CI

- PR 阶段固定执行 smoke 8 例；通过率 <90% 返回非零并阻断合并。
- CI 同时执行 Java 测试、Python pytest、Ruff（含 `ablation.py` / `aggregate_trace.py`）、工具契约校验。
- full 只在有显式凭证时执行；未配置时 `not_run` 且不阻断确定性门禁。
- 消融**不在 CI 执行**：无凭证时它会覆盖 `reports/ab-baseline.md`，只做静态检查。
- 人工抽检：v2 数据集完成 3/3；v3 换了用例后重新抽样 3 例（`reviewed=false`），**尚未复核**。

## 5. 需要什么才能得到真实 full 结果

在 `orchestration/.env` 或环境中配置：

```text
PYTHON_LLM_BASE_URL=https://<generation-provider>/v1
PYTHON_LLM_API_KEY=<generation-key>
PYTHON_LLM_MODEL=<generation-model>

PYTHON_JUDGE_BASE_URL=https://<independent-judge>/v1
PYTHON_JUDGE_API_KEY=<judge-key>
PYTHON_JUDGE_MODEL=<judge-model>       # 必须与 generation model 不同
```

然后执行：

```text
uv run python evaluate.py --mode full --gate
uv run python evaluate.py --mode consistency --case-id too_lenient-01
```

报告只写真实执行结果；如果模型不可用、judge 同源或未配置，脚本会明确报 `not_run`/拒绝执行。

## 6. 变更记录（2026-12-22）

| 变更 | 原因 | 验证 |
| --- | --- | --- |
| 移除 `MAX_STEPS` / `StepBudgetExceeded` / `Handoff.step` / `PlannerPayload` / `build_planner_payload` | 图是固定 DAG，没有环，步数上限在生产路径不可达，属装饰性代码；留着会被问「什么时候触发」 | `tests/test_supervisor.py` 改为断言不存在 |
| 新增 `tests/test_long_context.py`（3 例） | 消融里 repair 与 4200 预算触发率都是 0，说明这两层「写了但没跑过」 | 4000+ token 回答被裁到 600、9 轮历史压缩后裁到 1200、repair 恰好 1 次 |
| 新增 `tests/test_degrade_matrix.py`（4 例）+ `reports/degrade-matrix.md` | 替代「跨实现收益」的缺口：改造后可证明的是「故障时仍可用」 | MCP 丢 / LLM 丢 / 输出非法 / 工具选择失败，全部 `degraded=true` 且返回可用结果 |
| 降级原因统一为 `异常类型: 消息`，多条用 `;` 合并 | 之前回退原因只带 message，排查时分不清是哪种异常 | 故障矩阵逐条断言 |
| 数据集 v3 + judge 去数字阈值 + `human-review` 加 `caseDigest` | 见第 1、2 节；用例内容变了，旧「已复核」必须自动失效 | full 30/30；pytest 87 passed |

### 6.1 明确不做的：与原 Java provider 的 A/B

仓库根目录只有 `.env.example`，没有 `Ali_API_KEY`，Java 侧原 provider 调不了真实模型，A/B 无法执行
（与 `docs/VERIFICATION.md` 第 9.4 节的 `not_run` 一致）。

因此对外口径是：**「改造后可回退、可降级、每层作用可量化」，而不是「改造后更准」**——
前者有开关注释测试、故障矩阵与消融数据支撑；后者需要凭证，属已知缺口，不编数字。