# 故障降级矩阵

> 这份矩阵回答的是「编排层改造之后**更可控**」，而不是「更准」。
> 跨实现的准确率对照（Java provider vs Python 编排）因 Java 侧缺少模型凭证仍未做，
> 见 `docs/VERIFICATION.md` 第 9.4 节；故障行为则是可测的，而且零成本、可进 CI。

## 四类故障与断言

| # | 故障 | 注入方式 | 期望行为 | 断言位置 |
| ---: | --- | --- | --- | --- |
| 1 | MCP 不可达 | 工具调用抛 `RuntimeError` | 不抛出、`degraded=true`、原因含异常类型、**仍返回一句可用追问** | `tests/test_degrade_matrix.py::test_fault_1_mcp_down_still_returns_a_decision` |
| 2 | LLM 未配置 / 超时 | `invoke` 抛 `LlmUnavailable` | 确定性 fallback 产出追问；检索成功时**不把 MCP 误报为失败** | `::test_fault_2_llm_unavailable_degrades_deterministically` |
| 3 | 模型输出非法 | 总分与五维偏差 70，repair 一次仍非法 | 最多修复 1 次 → 再失败则降级，且**仍返回结构可用的评分** | `::test_fault_3_invalid_output_repairs_once_then_degrades` |
| 4 | 工具选择失败 | `invoke_tools` 超时 | 回退 `static` 规则、`degraded=true`、检索照常执行 | `::test_fault_4_tool_selection_failure_falls_back_to_static_retrieval` |

降级原因采用 `异常类型: 消息` 的拼装方式，多个原因用 `;` 合并，**不会只保留最后一个**。

## 三层证据

| 层级 | 覆盖内容 | 位置 |
| --- | --- | --- |
| 图级（可进 CI、零成本） | 上述 4 类故障的返回结构与降级原因 | `orchestration/tests/test_degrade_matrix.py` |
| HTTP 级（历史真实请求） | MCP 指向 `127.0.0.1:65534` 时仍 200 + `degraded=true` | `docs/evidence/mcp-unavailable.json` |
| 容器级 | MCP 初始化失败不阻止服务启动 | `docs/VERIFICATION.md` 第 6 节 |

## 复跑

```text
cd orchestration
uv run pytest -q tests/test_degrade_matrix.py tests/test_long_context.py
```

本轮结果：`7 passed`（4 条故障 + 3 条长上下文）。

## 长上下文：把「写了但没跑过」的分支压出来

消融里 `repair` 触发率与 4200 预算触发率都是 0——不是代码坏，而是 30 例短回答压不出来。
`tests/test_long_context.py` 专门构造超长回答 / 超长历史与一次非法输出，验证：

- 4000+ token 的回答被裁到 600 预算内，`degradedFields` 含 `answer`、`withinBudget=true`；
- 9 轮长历史先经「每 3 轮压缩」再裁到 1200 token，`degradedFields` 含 `history`；
- 首轮输出不合法时 `repaired=true`，恰好修复 1 次。

## 局限

- 用异常模拟故障，未覆盖真实网络抖动与 TCP 超时；
- 不含 Java 侧 5 秒外层超时（需要起后端才能验证）；
- 不构成「改造比原实现更好」的结论——那需要 A/B，而 A/B 缺凭证。