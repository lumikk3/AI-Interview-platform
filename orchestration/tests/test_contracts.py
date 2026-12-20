"""Owner 传递与 MCP 工具名称契约校验。"""
from __future__ import annotations

import json
from pathlib import Path

from app.context import TokenBudget, degrade_context

ROOT = Path(__file__).resolve().parents[1]


def test_budget_is_4200():
    budget = TokenBudget()
    assert budget.total == 4200


def test_degrade_order_retrieval_history_answer():
    seen: list[str] = []
    degrade_context(
        system="s",
        jd="j",
        history="历" * 1500,
        retrieval="检" * 1000,
        answer="答" * 800,
        on_degrade=seen.append,
    )
    assert seen == ["retrieval", "history", "answer"]


def test_followup_schema_and_examples_are_present():
    schema = json.loads((ROOT / "resources/prompt/interviewer/follow-up.schema.json").read_text("utf-8"))
    assert schema["properties"]["followUp"]["maxLength"] == 60
    examples = (ROOT / "resources/prompt/interviewer/follow-up.examples.jsonl").read_text("utf-8").splitlines()
    assert len([line for line in examples if line.strip()]) == 4


def test_tool_contract_names_match():
    tools = json.loads((ROOT.parent / "docs/tools.json").read_text("utf-8"))
    assert set(tools["tools"]) == {"search_question_bank", "run_code_judge", "search_resume_chunks"}
    assert tools["timeoutsMs"]["javaToPython"] == 5000
    assert tools["timeoutsMs"]["pythonDecision"] == 3500
    assert tools["timeoutsMs"]["pythonLlm"] == 3000
    assert tools["timeoutsMs"]["pythonMcpTool"] == 1500


def test_complete_agent_case_set():
    import json
    from collections import Counter
    path = Path(__file__).with_name("cases") / "agent_cases.jsonl"
    cases = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
    counts = Counter(case["category"] for case in cases)
    assert len(cases) == 30
    assert counts == {
        "should_followup": 5,
        "should_not_followup": 5,
        "off_topic": 5,
        "out_of_scope": 5,
        "too_strict": 5,
        "too_lenient": 5,
    }


def test_tool_contract_document_matches_client_arguments():
    import json
    root = Path(__file__).resolve().parents[1]
    contract = json.loads((root.parent / "docs" / "tools.json").read_text("utf-8"))
    expected = {
        "search_question_bank": {"ownerId", "query", "limit"},
        "run_code_judge": {"ownerId", "sessionId", "questionId", "language", "source", "visibleOnly"},
        "search_resume_chunks": {"ownerId", "resumeName", "query", "limit"},
    }
    assert {name: set(spec["parameters"]) for name, spec in contract["tools"].items()} == expected
    assert contract["timeoutsMs"]["javaToPython"] > contract["timeoutsMs"]["pythonDecision"]
    assert contract["timeoutsMs"]["pythonDecision"] > contract["timeoutsMs"]["pythonLlm"]
    assert contract["timeoutsMs"]["pythonLlm"] > contract["timeoutsMs"]["pythonMcpTool"]


def test_smoke_case_set_is_fixed_eight():
    from collections import Counter
    path = Path(__file__).with_name("cases") / "smoke_cases.jsonl"
    cases = [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]
    counts = Counter(case["category"] for case in cases)
    assert len(cases) == 8
    assert counts == {"should_followup": 2, "should_not_followup": 2,
                      "off_topic": 1, "out_of_scope": 1,
                      "too_strict": 1, "too_lenient": 1}


def test_python_client_payload_uses_contract_keys(monkeypatch):
    import asyncio

    from app.config import Settings
    from app.mcp.client import McpTools

    client = McpTools(Settings())
    calls: list[tuple[str, dict]] = []

    async def fake_call(name, arguments):
        calls.append((name, arguments))
        return {}

    monkeypatch.setattr(client, "call", fake_call)
    asyncio.run(client.search_question_bank("owner", "query", 9))
    asyncio.run(client.run_code_judge("owner", "session", "question", "java", "code", True))
    asyncio.run(client.search_resume_chunks("owner", "resume.pdf", "query", 9))
    assert set(calls[0][1]) == {"ownerId", "query", "limit"}
    assert set(calls[1][1]) == {"ownerId", "sessionId", "questionId", "language", "source", "visibleOnly"}
    assert set(calls[2][1]) == {"ownerId", "resumeName", "query", "limit"}


def test_cross_language_contract_is_exactly_the_unique_export():
    from verify_tools_contract import java_contract, python_contract

    contract = json.loads((ROOT.parent / "docs" / "tools.json").read_text("utf-8"))
    documented = {name: set(spec["parameters"]) for name, spec in contract["tools"].items()}
    assert java_contract() == documented
    assert python_contract() == documented
    assert not (ROOT.parent / "docs" / "tools" / "tools.json").exists()


def test_contract_types_and_required_match():
    from verify_tools_contract import (
        java_contract_details,
        python_contract_details,
        validate_contract,
    )

    contract = json.loads((ROOT.parent / "docs" / "tools.json").read_text("utf-8"))
    assert validate_contract(
        contract["tools"], java_contract_details(), python_contract_details()
    ) == []
    documented = contract["tools"]
    assert documented["search_question_bank"]["parameters"]["limit"]["type"] == "integer"
    assert documented["run_code_judge"]["parameters"]["visibleOnly"]["required"] is False


def test_contract_mismatch_is_rejected():
    from verify_tools_contract import validate_contract

    documented = {
        "demo": {"parameters": {"ownerId": {"type": "string", "required": True}}},
    }
    java = {"demo": {"parameters": {"ownerId": {"type": "string", "required": True}}}}
    python = {"demo": {"parameters": {"ownerId": {"type": "integer", "required": True}}}}
    errors = validate_contract(documented, java, python)
    assert any("类型不一致" in error for error in errors)


def test_total_budget_rejects_more_than_4200():
    import pytest
    with pytest.raises(ValueError, match="4200"):
        degrade_context(system="s", jd="j", history="", retrieval="", answer="", total_limit=4201)


def test_prompt_templates_render_with_declared_variables():
    from app.prompts import render_prompt

    follow = render_prompt("interviewer", "follow-up", {
        "role": "后端工程师", "jobDescription": "高并发", "rootQuestion": "如何做幂等？",
        "turns_text": "[]", "round": 0, "retrieval_text": "{}",
    })
    judge = render_prompt("judge", "evaluate", {
        "role": "后端工程师", "jobDescription": "高并发", "questionId": "q1",
        "questionText": "如何做幂等？", "transcript": "唯一键与状态机。", "durationSeconds": 60,
        "retrieval_text": "{}",
    })
    assert "目标岗位：后端工程师" in follow
    assert "候选人回答：唯一键与状态机。" in judge


def test_prompt_contract_rejects_missing_variable_before_llm():
    import pytest

    from app.prompts import PromptContractError, render_prompt

    with pytest.raises(PromptContractError, match="缺少必需变量"):
        render_prompt("judge", "evaluate", {
            "role": "后端工程师", "jobDescription": "高并发", "questionId": "q1",
            "questionText": "如何做幂等？", "transcript": "唯一键。", "retrieval_text": "{}",
        })

