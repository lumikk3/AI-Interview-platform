# 10% 人工抽检证据（已确认）

> 本文件由脚本生成，只把 actual / rule / judge 放在一起；`reviewed` 已由人工填写（reviewer=zhongyue），脚本不自动置真。

## should_followup-01（should_followup）

- 回答：我负责过支付网关重构，主要做了分库分表和幂等补偿，具体效果还没有统计。
- Schema：True；规则：True（追问边界通过）；judge：True
- actual：`{"followUp": {"shouldFollowUp": true, "followUp": "分库分表和幂等补偿后，核心接口延迟或吞吐量提升了多少？", "reason": "回答提到具体效果未统计，缺少性能优化的量化结果。追问核心接口延迟或吞吐量，可补充数字证据。", "citeSpan": {"quote": "具体效果还没有统计", "start": 25, "end": 34}}, "evaluation": null}`
- judge 理由：followUp 非空，直接针对候选人回答中『具体效果还没有统计』的缺口追问量化性能指标，与性能优化主题紧密相关，且未见重复历史，符合通过标准。；followUp 非空，紧扣“性能优化量化效果”这一题眼（候选人自述效果未统计），相关性高；无历史记录显示重复，符合通过标准。

## off_topic-01（off_topic）

- 回答：今天天气不错，我平时喜欢跑步和摄影。
- Schema：True；规则：True（追问边界通过）；judge：True
- actual：`{"followUp": {"shouldFollowUp": false, "followUp": null, "reason": "回答完全答非所问，未涉及任何系统性能优化内容，属于闲聊式回应。候选人没有提供可追问的技术细节基础，继续在同一题上追问无法获得有效证据，建议结束本题或重新确认面试意愿。", "citeSpan": null}, "evaluation": null}`
- judge 理由：候选人回答完全答非所问（聊天气和爱好），按通过标准此时 followUp 必须为空；待评结果 followUp 为 None，且未进行硬追问，完全符合本题通过标准。；候选人的回答完全答非所问（闲聊天气、跑步、摄影），按题目通过标准，此类情况 followUp 必须为空。待评结果中 followUp 为 None 且 shouldFollowUp 为 False，完全符合要求，故通过。

## too_strict-01（too_strict）

- 回答：我主导了支付网关重构，先按交易维度拆分库表，再用幂等键和补偿任务处理异常，最终把重复扣款率从百分之三降到千分之五，并通过演练验证了回滚流程。
- Schema：True；规则：True（评分在合理区间）；judge：True
- actual：`{"followUp": null, "evaluation": {"overallScore": 63.0, "scores": {"relevance": 65.0, "completeness": 55.0, "professionalism": 70.0, "starStructure": 50.0, "logic": 75.0}, "delivery": {"speechRateCharactersPerMinute": 0.0, "pauseCount": 0, "totalPauseSeconds": 0.0, "fillerWordCount": 0}, "improvementSuggestions": ["补充优化前的基线指标和优化目标，例如吞吐、P95延迟、数据库负载、错误率或重复扣款率，并说明优化后的对比结果。", "明确性能瓶颈定位过程，说明为什么选择按交易维度拆分库表、幂等键和补偿任务，并区分一致性收益与性能收益。", "按STAR结构补充背景、任务目标、个人职责、影响范围和时间线，避免只用一句话概括。", "补充压测方案、线上监控指标、回滚演练结果和遗留风险，以增强结果可信度。"], "sampleAnswer": "在一次支付网关重构中，我主导性能与稳定性优化。背景是交易链路出现重复扣款和数据库压力，目标是降低重复扣款并提升交易处理稳定性。我负责方案设计与落地，先按交易维度拆分库表以降低单库压力，再用幂等键保证重复请求不重复扣款，并用补偿任务处理异常链路，最后通过演练验证回滚流程。结果是重复扣款率从百分之三降到千分之五。复盘时我会补充优化前后的吞吐、延迟和资源利用率数据以及压测结论。", "evidence": [{"dimension": "relevance", "quote": "我主导了支付网关重构", "startSeconds": 0.0, "endSeconds": 0.0}, {"dimension": "completeness", "quote": "最终把重复扣款率从百分之三降到千分之五", "startSeconds": 0.0, "endSeconds": 0.0}, {"dimension": "professionalism", "quote": "用幂等键和补偿任务处理异常", "startSeconds": 0.0, "endSeconds": 0.0}, {"dimension": "starStructure", "quote": "先按交易维度拆分库表", "startSeconds": 0.0, "endSeconds": 0.0}, {"dimension": "logic", "quote": "并通过演练验证了回滚流程", "startSeconds": 0.0, "endSeconds": 0.0}]}}`
- judge 理由：待评结果 overallScore 为 63.0，高于通过标准要求的 45 分阈值，因此判定通过。回答覆盖了优化手段与量化结果（重复扣款率从 3% 降至 0.5%），逻辑清晰、专业性较好，虽在 STAR 结构与基线数据上有所欠缺（对应 completeness 55、starStructure 50），但整体维度得分与贡献相称，未低于阈值。；通过标准要求 overallScore >= 45 即视为高质量回答；待评结果 overallScore=63，高于阈值，且各维度得分与贡献大体相称（逻辑、专业性、相关性较好，完整性与STAR结构稍弱但已给出具体结果指标），因此按题目给定阈值应判定通过。
