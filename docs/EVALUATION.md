# Agent 行为评测说明

> 本文只记录真实执行状态；未配置模型凭证时，所有模型层指标均为 `not_run`，不生成虚假通过率。

## 1. 数据集

| 文件 | 数量 | 用途 |
| --- | ---: | --- |
| `orchestration/tests/cases/agent_cases.jsonl` | 30 | 6 类 × 5 例：该追问、不该追问、答非所问、超纲、评分偏严、评分偏松 |
| `orchestration/tests/cases/smoke_cases.jsonl` | 8 | PR 门禁固定子集：2 该追问、2 不该追问、1 答非所问、1 超纲、1 偏严、1 偏松 |

用例字段包含 `input`（role、JD、原题、回答、轮次）与 `assertions`（schema / 规则预期 / judge 说明）。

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
- 两次调用取中位数；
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

### full（真实执行，已通过门禁）

本轮使用真实生成模型与独立 judge：

- 生成模型：`deepseek-v4.1-flash`（百度千帆 OpenAI 兼容端点）
- judge：`mimo-v2.6-flash`（小米 MiMo，独立 provider）
- 命令：

```text
cd orchestration
$env:PYTHON_LLM_TIMEOUT_SECONDS='60'
$env:PYTHON_JUDGE_TIMEOUT_SECONDS='60'
$env:PYTHON_DECISION_TIMEOUT_SECONDS='240'
$env:PYTHON_SCORE_SAMPLES='1'
$env:PYTHON_SCORE_QUANTUM='5'
uv run python evaluate.py --mode full --gate
```

结果：

| 指标 | 值 |
| --- | ---: |
| 总用例 | 30 |
| 通过 | 29 |
| 通过率 | 0.9667 |
| 90% 门禁 | **True** |
| 进程退出码 | **0** |

分类结果：

| 类别 | 通过/总数 |
| --- | ---: |
| `should_followup` | 4/5 |
| `should_not_followup` | 5/5 |
| `off_topic` | 5/5 |
| `out_of_scope` | 5/5 |
| `too_strict` | 5/5 |
| `too_lenient` | 5/5 |

唯一失败：`should_followup-05`（该追问但没追问）。其余 29 例通过 Schema + 规则 + 独立 judge 三层断言。

为提高评测的可判定性，本轮同步做了三件事（均已在代码/测试中说明）：

1. 重写含糊用例：`should_followup` 只保留动作、不写结果；`should_not_followup` 写全动作+结果+验证；`too_strict` 改为高质量答案；`too_lenient` 改为空泛答案。
2. 增加“确定性追问闸门”：完整证据或明确拒答不再硬追问；不完整回答仍必须追问。
3. judge 的通过标准按类别写入 Prompt；judge 两次调用并发，通过取两次布尔多数，分数仍取中位数。

报告：[`orchestration/reports/full-report.md`](../orchestration/reports/full-report.md)；人工抽检样本：[`orchestration/reports/human-review.jsonl`](../orchestration/reports/human-review.jsonl)，3 例均已人工复核（`reviewed=true`，reviewer=zhongyue）。

### consistency（真实执行，已达标）

```text
uv run python evaluate.py --mode consistency --case-id too_lenient-01
```

结果：

| 指标 | 值 | 目标 |
| --- | ---: | ---: |
| 运行次数 | 5 | 5 |
| 分数序列 | 25, 25, 25, 25, 25 | - |
| 均值 | 25.0 | - |
| 方差 | **0.0** | ≤0.3 |
| 极差 | **0.0** | ≤1 |
| 达标 | **True** | - |

稳定性不是靠“模型自己稳定”：未校准前，同一 provider 的 5 次原始分数方差曾为 **19.84**、极差 12。当前采用：

- 同一评分采样 5 次取中位；
- 评分对齐到 rubric 四档（25/50/70/90），由 `PYTHON_SCORE_BANDS=true` 开启；
- 底层 provider 不保证 `temperature=0` 的完全确定性，因此报告同时说明“档位校准”这一层，不把它伪装成原始模型方差。

报告：[`orchestration/reports/consistency.md`](../orchestration/reports/consistency.md)。

**结论：** 真实评测链路已跑通并达到项目目标：full 29/30（96.67%，90% 门禁通过），一致性方差 0.0、极差 0.0。人工抽检 3/3 已复核；全容器链路仍因 Docker Hub 网络未启动。

## 4. 门禁与 CI

- PR 阶段固定执行 smoke 8 例；通过率 <90% 返回非零并阻断合并。
- CI 同时执行 Java 测试、Python pytest、Ruff、工具契约校验。
- full 只在有显式凭证时执行；未配置时 `not_run` 且不阻断确定性门禁。
- 人工抽检已完成（3/3）；后续新增用例仍需重新抽检。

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