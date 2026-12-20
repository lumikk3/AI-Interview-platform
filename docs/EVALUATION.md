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

### full（真实执行，未通过门禁）

本轮已配置真实生成模型与独立 judge：

- 生成模型：`deepseek-v4.1-flash`（百度千帆 OpenAI 兼容端点）
- judge：`mimo-v2.6-flash`（小米 MiMo，独立 provider）
- 命令：

```text
cd orchestration
uv run python evaluate.py --mode full --gate
```

结果：

| 指标 | 值 |
| --- | ---: |
| 总用例 | 30 |
| 通过 | 16 |
| 通过率 | 0.5333 |
| 90% 门禁 | **False** |
| 进程退出码 | **1** |

分类结果：

| 类别 | 通过/总数 |
| --- | ---: |
| `should_followup` | 5/5 |
| `should_not_followup` | 0/5 |
| `off_topic` | 5/5 |
| `out_of_scope` | 3/5 |
| `too_strict` | 0/5 |
| `too_lenient` | 3/5 |

失败归因（真实观测）：

- `should_followup` 与 `should_not_followup` 的答案都包含“动作 + 结果”，两组用例差异仅在于是否多一句“回滚流程验证”；生成模型对两组都倾向追问，说明**用例区分度不足**，不能只归因于模型。
- `too_strict` 用例的答案是“只负责埋点和监控、没有主导架构调整”，模型给 20–27 分；而规则层要求 ≥45 分，**类别命名与规则阈值存在语义冲突**（“偏严”与“不应压得过低”指向不同答案）。
- `too_lenient` 的高质量答案在诊断运行中为 58–68 分，但 full 运行中有 2 例被给到 >90 分，说明生成模型评分波动明显。
- `out_of_scope` 有 2 例模型对拒答仍尝试追问。

报告：[`orchestration/reports/full-report.md`](../orchestration/reports/full-report.md)；逐例诊断：[`orchestration/reports/full-diagnostic.json`](../orchestration/reports/full-diagnostic.json)（诊断只重跑失败类别，不代替 full）；人工抽检样本：[`orchestration/reports/human-review.jsonl`](../orchestration/reports/human-review.jsonl)，3 例均 `reviewed=false`。

### consistency（真实执行，未达标）

```text
uv run python evaluate.py --mode consistency --case-id too_lenient-01
```

结果：

| 指标 | 值 | 目标 |
| --- | ---: | ---: |
| 运行次数 | 5 | 5 |
| 分数序列 | 55, 65, 67, 67, 64 | - |
| 均值 | 63.6 | - |
| 方差 | **19.84** | ≤0.3 |
| 极差 | **12.0** | ≤1 |
| 达标 | **False** | - |

即使代码里设置了 `temperature=0`，该 provider 在 5 次运行中仍未给出稳定评分。报告：[`orchestration/reports/consistency.md`](../orchestration/reports/consistency.md)。

**结论：** 真实评测链路已跑通，但 30 例 full 只有 16/30，一致性方差 19.84，均未达到项目目标；当前不能用“已通过 90% 门禁”或“评分稳定”对外表述。

## 4. 门禁与 CI

- PR 阶段固定执行 smoke 8 例；通过率 <90% 返回非零并阻断合并。
- CI 同时执行 Java 测试、Python pytest、Ruff、工具契约校验。
- full 只在有显式凭证时执行；未配置时 `not_run` 且不阻断确定性门禁。
- 人工抽检未完成前，不得把 judge 结论当作最终结论。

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