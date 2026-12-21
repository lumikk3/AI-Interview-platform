"""LangGraph 状态与节点；业务数据始终保留在 Java。"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Annotated, Any, Literal, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.config import Settings
from app.context import TokenBudget, context_report, degrade_context, estimate_tokens
from app.contracts.models import EvaluationOutput, FollowUpDecision, TraceItem
from app.llm import LlmUnavailable, StructuredLlm
from app.mcp.client import McpTools
from app.memory import build_memory
from app.orchestration.supervisor import aggregate, route
from app.orchestration.tool_plan import plan_for, static_plan
from app.prompts import render_prompt
from app.validation import OutputValidationError, validate_and_repair

SYSTEM_TEXT = "面试官必须基于证据决定是否追问；评分必须按 rubric 输出结构化 JSON。"


def append_trace(left: list[TraceItem], right: list[TraceItem]) -> list[TraceItem]:
    return [*left, *right]


class GraphState(TypedDict, total=False):
    request: dict[str, Any]
    handoff: dict[str, Any]
    context: dict[str, str]
    context_inputs: dict[str, str]
    context_report: dict[str, Any]
    retrieved: dict[str, Any]
    tool_plan: dict[str, Any]
    decision: dict[str, Any]
    evaluation: dict[str, Any]
    raw_response: str
    degraded: bool
    degradation_reason: str | None
    validation_report: dict[str, Any]
    trace: Annotated[list[TraceItem], append_trace]


def _digest(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return f"sha256:{hashlib.sha256(text.encode()).hexdigest()[:12]}"


def _trace(step: str, agent: str, tool: str | None, started: float, payload: Any, tokens: int = 0) -> TraceItem:
    return TraceItem(step=step, agent=agent, tool=tool,
                     latencyMs=int((time.perf_counter() - started) * 1000),
                     tokenEstimate=tokens, digest=_digest(payload))


def clip_question(value: str) -> str:
    return value if len(value) <= 60 else value[:59] + "…"


def _merge_reason(previous: str | None, current: str) -> str:
    return current if not previous else f"{previous}; {current}"


COMPLETION_MARKERS = ("最终", "通过", "降到", "提升", "验证", "结果", "指标")
PARTIAL_MARKERS = ("没有", "未", "只负责", "仅", "还没", "暂未", "参与")
REFUSAL_MARKERS = ("不能透露", "未公开", "涉密", "超出范围", "不方便", "拒绝回答")


def _band_evaluation(evaluation: EvaluationOutput) -> EvaluationOutput:
    """把分数对齐到 rubric 四档，抵消 provider 在 temperature=0 下的随机抖动。"""
    score = evaluation.overallScore
    band = 25 if score < 40 else 50 if score < 60 else 70 if score < 80 else 90
    return evaluation.model_copy(update={
        "overallScore": float(band),
        "scores": evaluation.scores.model_copy(
            update={key: float(band) for key in evaluation.scores.model_dump()}),
    })


def _quantize_evaluation(evaluation: EvaluationOutput, quantum: int) -> EvaluationOutput:
    """把评分对齐到固定步长，降低 provider 非确定性；不改变证据和建议。"""
    if quantum <= 1:
        return evaluation
    dimensions = {
        key: max(0, min(100, round(value / quantum) * quantum))
        for key, value in evaluation.scores.model_dump().items()
    }
    overall = round(sum(dimensions.values()) / len(dimensions), 1)
    return evaluation.model_copy(update={
        "scores": evaluation.scores.model_copy(update=dimensions),
        "overallScore": overall,
    })


def _followup_guard(decision: FollowUpDecision, answer: str) -> tuple[FollowUpDecision, bool]:
    """确定性追问闸门：完整证据/明确拒答不再硬追问。

    这不是替代模型判断，而是把“安全边界”从概率判断变成可测试规则：
    - 明确拒答/超纲，不追问；
    - 回答已含至少两个结果证据标记且没有“只负责/没有/还没”等保留，不追问。
    """
    text = (answer or "").strip()
    if not text:
        return decision, False
    if any(marker in text for marker in REFUSAL_MARKERS):
        return FollowUpDecision(shouldFollowUp=False, followUp=None,
                                reason="确定性追问闸门：候选人明确拒答或超出范围", citeSpan=None), True
    if len(text) >= 40 and sum(marker in text for marker in COMPLETION_MARKERS) >= 2 \
            and not any(marker in text for marker in PARTIAL_MARKERS):
        return FollowUpDecision(shouldFollowUp=False, followUp=None,
                                reason="确定性追问闸门：回答已包含动作、结果与验证证据", citeSpan=None), True
    return decision, False


def _fallback_followup(context: dict[str, Any], reason: str) -> dict[str, Any]:
    """LLM 不可用时的可解释兜底，避免把离题、拒答或证据完整回答误判为需追问。"""
    turns = context.get("turns") or []
    answer = (turns[-1].get("answer") if turns else "") or ""
    root = (context.get("rootQuestion") or "").strip()
    compact = answer.strip()
    if len(compact) < 12:
        return FollowUpDecision(followUp=None, reason="回答太短，暂不追问").model_dump()
    if not root:
        return FollowUpDecision(followUp=None, reason="缺少原题上下文，暂不追问").model_dump()
    off_topic_markers = ("爱好", "跑步", "电影", "天气", "吃饭", "旅游")
    if any(marker in compact for marker in off_topic_markers):
        return FollowUpDecision(followUp=None, reason="回答与面试题无关，暂不追问").model_dump()
    scope_markers = ("不方便", "不能透露", "涉密", "超出范围", "不属于面试")
    if any(marker in compact for marker in scope_markers):
        return FollowUpDecision(followUp=None, reason="回答超出题目边界，暂不追问").model_dump()
    evidence_markers = ("最终", "把", "并通过", "结果", "指标")
    if len(compact) >= 60 and sum(marker in compact for marker in evidence_markers) >= 2:
        return FollowUpDecision(followUp=None, reason="回答包含行动与结果证据，无需追问").model_dump()
    question = clip_question(f"能否结合具体场景说明你在“{root[:24]}”中的做法和结果？")
    return FollowUpDecision(followUp=question, reason="LLM 不可用，采用确定性追问降级").model_dump()


def _fallback_evaluation(request: dict[str, Any], reason: str) -> dict[str, Any]:
    transcript = (request.get("transcript") or "").strip()
    length = len(transcript)
    base = 68.0 if length >= 120 else 60.0 if length >= 50 else 48.0
    scores = {
        "relevance": base + 4,
        "completeness": base if length >= 120 else base - 6,
        "professionalism": base + 2,
        "starStructure": base - 2 if length < 120 else base + 3,
        "logic": base,
    }
    return EvaluationOutput(
        overallScore=round(sum(scores.values()) / len(scores), 1),
        scores=scores,
        delivery={"speechRateCharactersPerMinute": 0, "pauseCount": 0,
                  "totalPauseSeconds": 0, "fillerWordCount": 0},
        improvementSuggestions=["补充具体场景、动作与量化结果。", "按 STAR 结构补齐任务、行动和结果。"],
        sampleAnswer=transcript[:900] or "请先补充一段完整回答。",
        evidence=[],
    ).model_dump()


class OrchestrationNodes:
    # 固定 DAG 只有 6 个节点；没有环，所以不设步数预算（预算在超时与 token 上）。
    def __init__(self, settings: Settings, llm: StructuredLlm, mcp: McpTools):
        self.settings = settings
        self.llm = llm
        self.mcp = mcp

    async def load_context(self, state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        request = state.get("request")
        if request is None:
            request = {key: value for key, value in state.items()
                       if key not in {"context", "context_inputs", "context_report",
                                      "retrieved", "decision", "evaluation"}}
        turns: list[dict[str, Any]] = []
        if request["operation"] == "follow_up":
            source = request.get("followUp") or {}
            turns = source.get("turns") or []
            answer = (turns[-1].get("answer", "") if turns else "")
        else:
            source = request.get("evaluation") or {}
            answer = source.get("transcript", "")
        if request.get("useInterrupt") and not answer.strip():
            # 显式开启时，只挂起等待这一轮答案；真实业务状态仍由 Java 保存。
            answer = interrupt({"type": "user_answer_required", "threadId": request["threadId"],
                                 "operation": request["operation"]})
            if request["operation"] == "follow_up":
                if not turns:
                    raise ValueError("追问中断恢复时必须提供至少一轮问答")
                turns[-1]["answer"] = answer
                request["followUp"] = source
            else:
                source["transcript"] = answer
                request["evaluation"] = source
        budget = TokenBudget()
        if not 1 <= self.settings.max_context_tokens <= budget.total:
            raise ValueError("PYTHON_MAX_CONTEXT_TOKENS 必须在 1 到 4200 之间")
        # 短期 + 中期 + 长期记忆只在单轮内构造；长期弱项由 Java 供给。
        memory = build_memory(turns, source.get("weaknessTop3", []))
        history = memory.history_text
        if memory.long_term_text:
            history = f"{history}\n{memory.long_term_text}"
        context_inputs = {
            "system": SYSTEM_TEXT,
            "jd": source.get("jobDescription", ""),
            "history": history,
            "answer": answer,
        }
        handoff = route(request)
        trace = [
            _trace("supervise", "supervisor", None, started,
                   {"task": handoff.task, "agent": handoff.agent,
                    "payloadKeys": sorted(handoff.payload)}),
            _trace("load_context", "supervisor", None, started,
                   {"memory": memory.trace_payload(), "operation": request["operation"]}),
        ]
        return {"request": request, "handoff": handoff.model_dump(),
                "context_inputs": context_inputs, "trace": trace}

    async def plan_tools(self, state: GraphState) -> dict[str, Any]:
        """决定本轮调用哪些只读 MCP 工具：static=改造前规则，llm=模型决策。"""
        started = time.perf_counter()
        request = state["request"]
        plan, rejected, fell_back = await plan_for(
            self.llm, request, self.settings.tool_selection)
        trace = [_trace("plan_tools", "supervisor", plan.mode, started,
                        {"plan": plan.model_dump(), "rejected": rejected})]
        updates: dict[str, Any] = {"tool_plan": plan.model_dump(), "trace": trace}
        if fell_back:
            # 工具选择失败只降级这一环，主流程继续走确定性检索。
            updates["degraded"] = True
            updates["degradation_reason"] = _merge_reason(
                state.get("degradation_reason"), plan.rationale)
        return updates

    async def retrieve(self, state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        request = state["request"]
        plan = state.get("tool_plan") or static_plan(request).model_dump()
        retrieved: dict[str, Any] = {"chunks": [], "items": [], "calls": []}
        failure: str | None = None
        for call in plan.get("calls") or []:
            name = str(call.get("name", ""))
            arguments = dict(call.get("arguments") or {})
            try:
                payload = await getattr(self.mcp, name)(**arguments)
                if name == "search_resume_chunks":
                    retrieved["chunks"] = payload
                else:
                    retrieved["items"] = payload
                retrieved["calls"].append({"name": name, "ok": True})
            except Exception as exc:  # noqa: BLE001 - SDK、网络或序列化异常都必须确定性降级。
                failure = _merge_reason(failure, f"{name}: {type(exc).__name__}: {exc}")
                retrieved["calls"].append(
                    {"name": name, "ok": False, "error": type(exc).__name__})
        # 检索结果必须进入预算，而不是在预算之后直接拼进 Prompt。
        inputs = state["context_inputs"]
        degraded_fields: list[str] = []
        context = degrade_context(
            system=inputs["system"], jd=inputs["jd"], history=inputs["history"],
            retrieval=json.dumps(retrieved, ensure_ascii=False),
            answer=inputs["answer"], total_limit=self.settings.max_context_tokens,
            on_degrade=degraded_fields.append)
        report = context_report(context, total_limit=self.settings.max_context_tokens,
                                degraded_fields=degraded_fields)
        trace = [_trace("retrieve", "retriever", "mcp", started,
                        {"retrieved": retrieved, "error": failure,
                         "planMode": plan.get("mode")})]
        trace.append(_trace("context", "supervisor", None, started, report,
                            report["promptTokens"]))
        updates: dict[str, Any] = {
            "retrieved": retrieved, "context": context, "context_report": report,
            "trace": trace,
        }
        if failure:
            updates["degraded"] = True
            updates["degradation_reason"] = _merge_reason(
                state.get("degradation_reason"), failure)
        return updates

    async def followup(self, state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        request = state["request"]
        if request["operation"] != "follow_up":
            return {"trace": [_trace("followup", "interviewer", None, started, {"skipped": True})]}
        context = state["context"]
        try:
            source = state["handoff"]["payload"]
            system = render_prompt("interviewer", "follow-up", {
                "role": source.get("role", ""),
                "jobDescription": context["jd"],
                "rootQuestion": source.get("rootQuestion", ""),
                "turns_text": context["history"],
                "round": source.get("round", 0),
                "retrieval_text": context["retrieval"],
            })
            user = json.dumps({"answer": context["answer"]}, ensure_ascii=False)
            result = await self.llm.invoke(system=system, user=user, schema=FollowUpDecision)
            decision, repair_result, validation = await validate_and_repair(
                initial=result.payload, schema=FollowUpDecision, kind="follow_up", llm=self.llm,
                system=system, user=user,
                transcript=context["answer"],
                history=(request.get("followUp") or {}).get("turns") or [],
            )
            raw = repair_result.raw if repair_result is not None else result.raw
            decision, guarded = _followup_guard(decision, context["answer"])
            trace_payload = {"output": decision.model_dump(), "validation": validation.as_dict(),
                             "guardApplied": guarded}
            return {"decision": decision.model_dump(), "raw_response": raw, "validation_report": validation.as_dict(),
                    "trace": [_trace("followup", "interviewer", None, started, trace_payload,
                                     estimate_tokens(system) + estimate_tokens(user))]}
        except (LlmUnavailable, OutputValidationError) as exc:
            decision = _fallback_followup(request.get("followUp") or {}, str(exc))
            return {"decision": decision, "raw_response": "", "degraded": True,
                    "degradation_reason": _merge_reason(
                        state.get("degradation_reason"), f"{type(exc).__name__}: {exc}"),
                    "trace": [_trace("followup", "interviewer", None, started, decision,
                                     estimate_tokens(context["answer"]))]}

    def route_after_followup(self, state: GraphState) -> Literal["evaluate", "emit"]:
        return "evaluate" if state["request"].get("operation") == "evaluate" else "emit"

    async def evaluate(self, state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        request = state["request"]
        if request["operation"] != "evaluate":
            return {"trace": [_trace("evaluate", "judge", None, started, {"skipped": True})]}
        context = state["context"]
        try:
            source = state["handoff"]["payload"]
            system = render_prompt("judge", "evaluate", {
                "role": source.get("role", ""),
                "jobDescription": context["jd"],
                "questionId": source.get("questionId", ""),
                "questionText": source.get("questionText", ""),
                "transcript": context["answer"],
                "durationSeconds": source.get("durationSeconds"),
                "retrieval_text": context["retrieval"],
            })
            user = json.dumps({"transcript": context["answer"]}, ensure_ascii=False)
            # 可选自一致性：评测/一致性场景采样 N 次，取中位回应；默认 1 次，不影响在线链路。
            samples = max(1, min(self.settings.score_samples, 7))
            quantum = max(1, min(self.settings.score_quantum, 20))
            responses: list[tuple[Any, Any]] = []
            last_error: Exception | None = None
            for _ in range(samples):
                try:
                    response = await self.llm.invoke(
                        system=system, user=user, schema=EvaluationOutput)
                    payload = response.payload
                    if isinstance(payload, EvaluationOutput):
                        payload = _quantize_evaluation(payload, quantum)
                        if self.settings.score_bands:
                            payload = _band_evaluation(payload)
                    responses.append((response, payload))
                except LlmUnavailable as exc:
                    last_error = exc
            if not responses:
                raise last_error or LlmUnavailable("评分采样全部失败")
            responses.sort(key=lambda item: getattr(item[1], "overallScore", 0))
            chosen_response, chosen_payload = responses[len(responses) // 2]
            evaluation, repair_result, validation = await validate_and_repair(
                initial=chosen_payload, schema=EvaluationOutput, kind="evaluate", llm=self.llm,
                system=system, user=user, transcript=context["answer"],
            )
            raw = repair_result.raw if repair_result is not None else chosen_response.raw
            trace_payload = {"output": evaluation.model_dump(), "validation": validation.as_dict(),
                             "samples": samples, "quantum": quantum,
                             "bands": self.settings.score_bands}
            return {"evaluation": evaluation.model_dump(), "raw_response": raw, "validation_report": validation.as_dict(),
                    "trace": [_trace("evaluate", "judge", None, started, trace_payload,
                                     (estimate_tokens(system) + estimate_tokens(user)) * samples)]}
        except (LlmUnavailable, OutputValidationError) as exc:
            evaluation = _fallback_evaluation(request.get("evaluation") or {}, str(exc))
            return {"evaluation": evaluation, "raw_response": "", "degraded": True,
                    "degradation_reason": _merge_reason(
                        state.get("degradation_reason"), f"{type(exc).__name__}: {exc}"),
                    "trace": [_trace("evaluate", "judge", None, started, evaluation,
                                     estimate_tokens(context["answer"]))]}

    async def emit(self, state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        return {"trace": [_trace("emit", "supervisor", None, started, aggregate(state))]}

    def build(self, checkpointer=None):
        graph = StateGraph(GraphState)
        graph.add_node("load_context", self.load_context)
        graph.add_node("plan_tools", self.plan_tools)
        graph.add_node("retrieve", self.retrieve)
        graph.add_node("followup", self.followup)
        graph.add_node("evaluate", self.evaluate)
        graph.add_node("emit", self.emit)
        graph.add_edge(START, "load_context")
        graph.add_edge("load_context", "plan_tools")
        graph.add_edge("plan_tools", "retrieve")
        graph.add_edge("retrieve", "followup")
        graph.add_conditional_edges("followup", self.route_after_followup,
                                    {"evaluate": "evaluate", "emit": "emit"})
        graph.add_edge("evaluate", "emit")
        graph.add_edge("emit", END)
        return graph.compile(checkpointer=checkpointer or InMemorySaver())




