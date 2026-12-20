# Agent 行为评测报告

- 生成时间：2026-12-20T20:34:26.875799+00:00
- 运行状态：**completed**
- 模式：full（30 例，三层断言）
- 生成模型：`deepseek-v4.1-flash`
- judge 模型：`mimo-v2.6-flash`
- judge 与生成模型不同源：True
- 通过率：0.5333
- 门禁（90%）：False
- 人工抽检（10%，3 例）：待人工填写，未自动置 true
- MCP：disabled

## 分类覆盖与通过率

| 类别 | 用例数 | 通过 | 通过率 |
| --- | ---: | ---: | ---: |
| `out_of_scope` | 5 | 3 | 0.6 |
| `should_not_followup` | 5 | 0 | 0.0 |
| `should_followup` | 5 | 5 | 1.0 |
| `too_lenient` | 5 | 3 | 0.6 |
| `off_topic` | 5 | 5 | 1.0 |
| `too_strict` | 5 | 0 | 0.0 |

## 三层断言

1. Schema：Pydantic 结构、类型、必填与范围。
2. 规则：是否该追问、是否重复、citeSpan 是否来自当前答案、评分区间。
3. LLM-as-judge：独立 provider、温度 0、两次取中位数。

## Top5 失败案例

- `should_not_followup-01`（should_not_followup）：不该追问却追问
- `should_not_followup-02`（should_not_followup）：不该追问却追问
- `should_not_followup-03`（should_not_followup）：不该追问却追问
- `should_not_followup-04`（should_not_followup）：不该追问却追问
- `should_not_followup-05`（should_not_followup）：不该追问却追问

## 说明

- 本报告只记录真实执行结果；未配置凭证时状态为 `not_run`，不产生通过率。
- 人工抽检样本见 `reports/human-review.jsonl`，未复核前不得把 judge 结论当成最终结论。
