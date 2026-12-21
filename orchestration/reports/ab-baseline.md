# 编排层消融评测报告

- 生成时间：2026-12-21T17:34:39.774864+00:00
- 运行状态：**completed**
- 用例：30 例（同一批，来自 `tests/cases/agent_cases.jsonl`）
- 生成模型：`deepseek-v4.1-flash`
- judge 模型：`mimo-v2.6-flash`（与生成模型不同源：True）
- 并发度：4
- 检索：确定性 `StubMcp`（固定语料，各变体一致）

## 方法

同一批用例、同一 judge、同一并发度，每次只改一个变量：

| 变体 | 改动 | 证明什么 |
| --- | --- | --- |
| `baseline` | 改造后的默认链路：确定性闸门 + 一次 repair + 4200 预算 + 静态工具选择 | 现状 |
| `no_guard` | 去掉确定性追问闸门，追问与否完全由模型决定 | 关闸门 |
| `no_repair` | 校验失败不再调用 repair，直接判失败/降级 | 关 repair |
| `no_budget` | 不做 4200 裁剪，观察裁剪触发率与 token 差异 | 关预算 |
| `tool_llm` | 检索工具的选择交给模型（只读白名单 + 作用域强制） | 模型选工具 |

> 这不是「Python 编排 vs 原 Java provider」的 A/B：后者需要同时起后端、数据库与模型凭证，
> 在 `docs/VERIFICATION.md` 中仍记为 `not_run`。消融只回答「改造里的哪一层在起作用」。

## 总体结果

| 变体 | 通过率 | 降级率 | repair 率 | 超预算率 | p50 ms | p95 ms | 均 prompt token | 工具模式 | 均工具调用 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| `baseline` | 30/30（100.00%） | 0% | 0% | 0% | 4680 | 14051 | 169.7 | static | 0.33 |
| `no_guard` | 24/30（80.00%） | 0% | 3% | 0% | 4015 | 15658 | 169.7 | static | 0.33 |
| `no_repair` | 30/30（100.00%） | 0% | 0% | 0% | 4944 | 15359 | 169.7 | static | 0.33 |
| `no_budget` | 30/30（100.00%） | 0% | 0% | 0% | 4067 | 16064 | 169.7 | static | 0.33 |
| `tool_llm` | 30/30（100.00%） | 0% | 0% | 0% | 8839 | 18211 | 189.2 | llm | 0.63 |

> p50/p95 是单次请求的编排墙钟耗时（不含 judge）。逐例记录见 `reports/ab-baseline.records.jsonl`，
> 可用 `aggregate_trace.py` 重新聚合；节点级分解需要原始响应（含 trace steps）。

## 分类通过率

| 类别 | `baseline` | `no_guard` | `no_repair` | `no_budget` | `tool_llm` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `off_topic` | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| `out_of_scope` | 5/5 | 2/5 | 5/5 | 5/5 | 5/5 |
| `should_followup` | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| `should_not_followup` | 5/5 | 2/5 | 5/5 | 5/5 | 5/5 |
| `too_lenient` | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| `too_strict` | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |

## 结论与局限

- **噪声下限**：本批 30 例，1 例 = 3.33pp。只把 ≥2 例的差异当结论，单例翻转按抖动处理。
- `no_guard`：24/30（相对 baseline -6 例）；repair 触发 3%、超预算 0%、降级 0%；均 prompt token 169.7；p95 15658 ms；均工具调用 0.33。
- `no_repair`：30/30（相对 baseline +0 例）；repair 触发 0%、超预算 0%、降级 0%；均 prompt token 169.7；p95 15359 ms；均工具调用 0.33。
- `no_budget`：30/30（相对 baseline +0 例）；repair 触发 0%、超预算 0%、降级 0%；均 prompt token 169.7；p95 16064 ms；均工具调用 0.33。
- `tool_llm`：30/30（相对 baseline +0 例）；repair 触发 0%、超预算 0%、降级 0%；均 prompt token 189.2；p95 18211 ms；均工具调用 0.63。
- **闸门在替模型做决定**：去掉 `_followup_guard` 后掉分集中在 `should_not_followup` 5/5 → 2/5；`out_of_scope` 5/5 → 2/5。「回答完整/明确拒答就不追问」这类判断主要由确定性规则完成，而不是模型；评测若不把闸门单列，通过率会把规则的能力记在模型头上。
- `no_repair` 与 baseline 同为 30/30，且 baseline 的 repair 触发率为 0：这 30 例全部一次通过 Schema/规则校验，**这套用例压不出 repair 的价值**；要测它需要更长的回答或更差的模型输出分布。
- `no_budget` 的超预算率与 baseline 同为 0（通过 30/30，相对 baseline +0 例）：4200 预算在这批短用例上从未触发，裁剪配置对它没有影响；预算的价值只在长历史/长回答场景可见，不能用这批用例否定它。
- `tool_llm`：通过数 30/30 与 baseline 相同，但工具调用从 0.33 次/例升到 0.63 次/例，均 prompt token +19.5，p50 +4159.0 ms、p95 +4160.0 ms。**在这批用例上「模型选工具」是纯成本**（多一次规划调用、多几次检索），没有通过率收益；所以默认 static，只在「检索需求随证据变化」的场景才开 llm。
- 局限：用例是 10 个岗位/题目 × 3 类答案（每类 5 例），规模与多样性仍不足以代表真实分布；本报告证明的是「变量之间的相对差」，不是「绝对质量」。
- 局限：judge 与生成模型不同源，但仍属同代模型族，存在共同偏好；人工抽检只在 full 评测做。
- 复跑：`uv run python ablation.py`（需 `PYTHON_LLM_*` 与 `PYTHON_JUDGE_*`）；只重渲染报告：`uv run python ablation.py --report-from reports/ab-baseline.json`。
