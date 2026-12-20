"""跨语言工具契约校验：Java @McpTool ↔ Python client ↔ docs/tools.json。"""
from __future__ import annotations

import inspect
import json
import re
import sys
from pathlib import Path

from app.config import Settings
from app.mcp.client import McpTools

ROOT = Path(__file__).resolve().parent
CONTRACT = ROOT.parent / "docs" / "tools.json"
JAVA_TOOLS = ROOT.parent / "consumer/src/main/java/com/guangge/Interview/orchestration/JavaMcpTools.java"


def java_contract() -> dict[str, set[str]]:
    source = JAVA_TOOLS.read_text("utf-8")
    result: dict[str, set[str]] = {}
    for match in re.finditer(r'@McpTool\s*\(\s*name\s*=\s*"([^"]+)"', source):
        name = match.group(1)
        method_start = source.find("public Map<String, Object>", match.end())
        method_end = source.find(") {", method_start)
        if method_start < 0 or method_end < 0:
            raise ValueError(f"无法解析 Java MCP 方法: {name}")
        parameters = source[method_start:method_end]
        result[name] = set(re.findall(
            r'@McpToolParam(?:[^)]*)\)\s*(?:String|Integer|Boolean)\s+(\w+)', parameters, re.S))
    return result


def python_contract() -> dict[str, set[str]]:
    signatures = {
        "search_question_bank": McpTools.search_question_bank,
        "run_code_judge": McpTools.run_code_judge,
        "search_resume_chunks": McpTools.search_resume_chunks,
    }
    aliases = {
        "owner_id": "ownerId", "session_id": "sessionId", "question_id": "questionId",
        "visible_only": "visibleOnly", "resume_name": "resumeName",
    }
    result = {}
    for name, method in signatures.items():
        result[name] = {
            aliases.get(parameter.name, parameter.name)
            for parameter in inspect.signature(method).parameters.values()
            if parameter.name != "self"
        }
    return result


def main() -> None:
    contract = json.loads(CONTRACT.read_text("utf-8"))
    documented = {name: set(spec["parameters"]) for name, spec in contract["tools"].items()}
    java = java_contract()
    python = python_contract()
    errors = []
    for label, actual in (("Java", java), ("Python", python)):
        if actual != documented:
            errors.append(f"{label} 契约不一致: {actual!r} != {documented!r}")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        sys.exit(1)
    printable = {name: sorted(parameters) for name, parameters in documented.items()}
    print(json.dumps({"status": "ok", "source": str(CONTRACT), "tools": printable}, ensure_ascii=False))


if __name__ == "__main__":
    main()
