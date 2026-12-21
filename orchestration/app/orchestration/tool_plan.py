"""工具选择：`static`（确定性规则）与 `llm`（模型决策）两种模式。

设计约束（写进文档，也是答辩要点）：

- **模型只能选只读工具**。唯一有副作用的 `run_code_judge` 不进入工具白名单：
  它会消耗配额、跑别人的代码，交给模型等于把成本和副作用暴露给概率；
- **模型只能影响检索参数，不能影响作用域**。`owner_id` 永远由请求方给定并覆盖模型的输出，
  模型编造的 owner / 简历名会被丢弃，避免越权检索；
- 默认 `static`，与改造前行为逐字一致；`llm` 只在评测/灰度开启，失败自动回退 static。
"""
from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field

# 只读、可交给模型决策的工具；副作用工具刻意不在此列。
READ_ONLY_TOOLS: tuple[str, ...] = ("search_question_bank", "search_resume_chunks")
SIDE_EFFECT_TOOLS: tuple[str, ...] = ("run_code_judge",)
MAX_TOOL_CALLS = 2

_QUERY_MAX = 300
_LIMITS = {"search_question_bank": 5, "search_resume_chunks": 3}


class ToolCall(BaseModel):
    name: Literal["search_question_bank", "search_resume_chunks"]
    arguments: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(default="", max_length=200)


class ToolPlan(BaseModel):
    mode: Literal["static", "llm", "fallback"]
    calls: list[ToolCall] = Field(default_factory=list, max_length=MAX_TOOL_CALLS)
    rationale: str = Field(default="", max_length=300)


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_question_bank",
            "description": "检索同一 owner 的题库，拿到同题参考要点。评分场景可调用一次。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索词，通常是题干"},
                    "limit": {"type": "integer", "description": "返回条数，最多 5"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_resume_chunks",
            "description": "检索同一 owner 的简历片段，拿到与本题相关的项目证据。追问场景可调用一次。",
            "parameters": {
                "type": "object",
                "properties": {
                    "resume_name": {"type": "string", "description": "请求中给定的简历名"},
                    "query": {"type": "string", "description": "检索词，通常是原题"},
                    "limit": {"type": "integer", "description": "返回条数，最多 3"},
                },
                "required": ["query"],
            },
        },
    },
]


def _owner(request: dict[str, Any]) -> str:
    operation = request.get("operation")
    source = request.get("followUp") if operation == "follow_up" else request.get("evaluation")
    return str((source or {}).get("ownerId", ""))


def static_plan(request: dict[str, Any]) -> ToolPlan:
    """改造前的确定性规则，逐字保留：有简历名才检索简历，评分才检索题库。"""
    if request.get("operation") == "follow_up":
        source = request.get("followUp") or {}
        resume_name = str(source.get("resumeName") or "").strip()
        if not resume_name:
            return ToolPlan(mode="static", rationale="追问且无简历名，不检索")
        return ToolPlan(
            mode="static",
            rationale="追问且有简历名，检索简历片段",
            calls=[ToolCall(
                name="search_resume_chunks",
                arguments={"owner_id": _owner(request), "resume_name": resume_name,
                           "query": str(source.get("rootQuestion", ""))},
                reason="追问需要简历证据",
            )],
        )
    source = request.get("evaluation") or {}
    return ToolPlan(
        mode="static",
        rationale="评分需要同题参考",
        calls=[ToolCall(
            name="search_question_bank",
            arguments={"owner_id": _owner(request),
                       "query": str(source.get("questionText", "")), "limit": 3},
            reason="评分需要同题参考要点",
        )],
    )


def _plan_prompt(request: dict[str, Any]) -> tuple[str, str]:
    operation = request.get("operation")
    source = (request.get("followUp") if operation == "follow_up" else request.get("evaluation")) or {}
    system = (
        "你是检索调度器。只能用给定的只读工具检索同一 owner 的资料，最多调用 "
        f"{MAX_TOOL_CALLS} 次。资料已足够判断时不要调用任何工具。"
        "不要编造 ownerId 或简历名；不要试图执行代码或写数据。"
    )
    user = json.dumps({
        "operation": operation,
        "role": source.get("role", ""),
        "jobDescription": str(source.get("jobDescription", ""))[:800],
        "rootQuestion": source.get("rootQuestion", ""),
        "questionText": source.get("questionText", ""),
        "round": source.get("round", 0),
        "hasResume": bool(str(source.get("resumeName") or "").strip()),
        "task": "决定本轮是否需要检索、检索哪个工具；不需要则不调用。",
    }, ensure_ascii=False)
    return system, user


def _sanitize(request: dict[str, Any], raw_calls: list[dict[str, Any]]) -> tuple[ToolPlan, list[str]]:
    """把模型的工具调用收敛到白名单、作用域与上限之内。"""
    operation = request.get("operation")
    source = (request.get("followUp") if operation == "follow_up" else request.get("evaluation")) or {}
    owner = _owner(request)
    resume_name = str(source.get("resumeName") or "").strip()
    rejected: list[str] = []
    calls: list[ToolCall] = []

    for raw in list(raw_calls)[:MAX_TOOL_CALLS + 2]:
        name = str((raw or {}).get("name", ""))
        args = dict((raw or {}).get("args") or (raw or {}).get("arguments") or {})
        if name in SIDE_EFFECT_TOOLS:
            rejected.append(f"{name}: 副作用工具不交给模型")
            continue
        if name not in READ_ONLY_TOOLS:
            rejected.append(f"{name}: 不在白名单")
            continue
        if len(calls) >= MAX_TOOL_CALLS:
            rejected.append(f"{name}: 超过 {MAX_TOOL_CALLS} 次上限")
            continue
        if name == "search_resume_chunks":
            asked = str(args.get("resume_name") or "").strip()
            if not resume_name:
                rejected.append("search_resume_chunks: 本轮请求没有简历名")
                continue
            if asked and asked != resume_name:
                rejected.append("search_resume_chunks: 简历名与请求不一致")
                continue
            arguments: dict[str, Any] = {
                "owner_id": owner,  # 作用域永远由请求方决定，模型无法改写
                "resume_name": resume_name,
                "query": str(args.get("query") or source.get("rootQuestion", ""))[:_QUERY_MAX],
            }
        else:
            arguments = {
                "owner_id": owner,
                "query": str(args.get("query") or source.get("questionText", ""))[:_QUERY_MAX],
                "limit": max(1, min(int(args.get("limit") or 3), _LIMITS[name])),
            }
        calls.append(ToolCall(name=name, arguments=arguments,
                              reason=str((raw or {}).get("reason", ""))[:200]))

    return ToolPlan(mode="llm", calls=calls,
                    rationale="模型选择" + (f"（丢弃 {len(rejected)} 个非法调用）" if rejected else "")), rejected


async def llm_plan(llm: Any, request: dict[str, Any]) -> tuple[ToolPlan, list[str]]:
    """让模型决定是否/检索什么；调用失败由上层回退 static。"""
    system, user = _plan_prompt(request)
    raw_calls = await llm.invoke_tools(system=system, user=user, tools=TOOL_SCHEMAS)
    return _sanitize(request, raw_calls)


async def plan_for(llm: Any, request: dict[str, Any], mode: str) -> tuple[ToolPlan, list[str], bool]:
    """返回 (计划, 被拒调用, 是否发生回退)。"""
    if str(mode or "static").lower() != "llm":
        return static_plan(request), [], False
    try:
        plan, rejected = await llm_plan(llm, request)
    except Exception as exc:  # noqa: BLE001 - 工具选择失败不能阻塞主流程
        fallback = static_plan(request).model_copy(update={
            "mode": "fallback",
            "rationale": f"工具选择失败，回退静态规则: {type(exc).__name__}",
        })
        return fallback, [], True
    if rejected and not plan.calls:
        fallback = static_plan(request).model_copy(update={
            "mode": "fallback",
            "rationale": f"模型调用全部被拒（{rejected[0]}），回退静态规则",
        })
        return fallback, rejected, True
    return plan, rejected, False