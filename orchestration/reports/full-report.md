# Agent 行为评测报告

- 生成时间：2026-12-20T18:11:04.940893+00:00
- 运行状态：**not_run**
- 原因：未配置与生成模型不同源的独立 judge provider
- 通过率：N/A（未执行真实 LLM，禁止伪造）
- 用例总数：30（6 类 × 5 例）

## 分类覆盖

| 类别 | 用例数 | 执行状态 |
| --- | ---: | --- |
| `should_followup` | 5 | not_run |
| `should_not_followup` | 5 | not_run |
| `off_topic` | 5 | not_run |
| `out_of_scope` | 5 | not_run |
| `too_strict` | 5 | not_run |
| `too_lenient` | 5 | not_run |

## 三层断言设计

1. Schema：Pydantic/JSON Schema 校验，O(1)。
2. 规则表达式：引用原文、不重复历史、类别边界等确定性断言。
3. LLM-as-judge：独立 provider、温度 0、两次取中位、10% 人工抽检（当前未联调）。

## Top5 失败案例

未联调，暂不生成失败案例。

## 评分一致性

- 一致性：未执行；真实一致性必须来自同一回答的 5 次独立推理

## 与上次对比

上次报告存在；本次未联调，不比较模型指标

> 本报告只记录真实执行状态；未配置模型凭证时不会把 fixture 结构校验冒充为模型通过率。
