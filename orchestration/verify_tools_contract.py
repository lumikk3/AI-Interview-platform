"""跨语言工具契约校验：Java @McpTool ↔ Python client ↔ docs/tools.json。

除名称外，还校验参数类型与 required；只比名称会让“String vs Integer”这类
跨语言漂移漏到运行时。
"""
from __future__ import annotations

import inspect
import json
import re
import sys
from pathlib import Path

from app.mcp.client import McpTools

ROOT = Path(__file__).resolve().parent
CONTRACT = ROOT.parent / "docs" / "tools.json"
JAVA_TOOLS = ROOT.parent / "consumer/src/main/java/com/zhongyue/interview/orchestration/JavaMcpTools.java"

JAVA_TYPES = {"String": "string", "Integer": "integer", "Boolean": "boolean"}
PYTHON_TYPES = {str: "string", int: "integer", bool: "boolean"}
ALIASES = {
    "owner_id": "ownerId", "session_id": "sessionId", "question_id": "questionId",
    "visible_only": "visibleOnly", "resume_name": "resumeName",
}
TOOL_METHODS = {
    "search_question_bank": McpTools.search_question_bank,
    "run_code_judge": McpTools.run_code_judge,
    "search_resume_chunks": McpTools.search_resume_chunks,
}


def java_contract_details() -> dict[str, dict[str, dict[str, object]]]:
    source = JAVA_TOOLS.read_text("utf-8")
    result: dict[str, dict[str, dict[str, object]]] = {}
    for match in re.finditer(r'@McpTool\s*\(\s*name\s*=\s*"([^"]+)"', source):
        name = match.group(1)
        method_start = source.find("public Map<String, Object>", match.end())
        method_end = source.find(") {", method_start)
        if method_start < 0 or method_end < 0:
            raise ValueError(f"无法解析 Java MCP 方法: {name}")
        parameters = source[method_start:method_end]
        params: dict[str, dict[str, object]] = {}
        for parameter in re.finditer(
            r"@McpToolParam\((.*?)\)\s*(String|Integer|Boolean)\s+(\w+)",
            parameters,
            re.DOTALL,
        ):
            annotation, java_type, param_name = parameter.groups()
            params[param_name] = {
                "type": JAVA_TYPES[java_type],
                "required": bool(re.search(r"required\s*=\s*true", annotation)),
            }
        result[name] = {"parameters": params}
    return result


def java_contract() -> dict[str, set[str]]:
    """兼容旧测试：只返回名称集合。"""
    return {
        name: set(spec["parameters"])
        for name, spec in java_contract_details().items()
    }


def python_contract_details() -> dict[str, dict[str, dict[str, object]]]:
    result: dict[str, dict[str, dict[str, object]]] = {}
    for name, method in TOOL_METHODS.items():
        params: dict[str, dict[str, object]] = {}
        for parameter in inspect.signature(method).parameters.values():
            if parameter.name == "self":
                continue
            annotation = parameter.annotation
            if isinstance(annotation, str):
                annotation = {"str": str, "int": int, "bool": bool}.get(annotation)
            params[ALIASES.get(parameter.name, parameter.name)] = {
                "type": PYTHON_TYPES.get(annotation, str(annotation)),
                "required": parameter.default is inspect.Parameter.empty,
            }
        result[name] = {"parameters": params}
    return result


def python_contract() -> dict[str, set[str]]:
    """兼容旧测试：只返回名称集合。"""
    return {
        name: set(spec["parameters"])
        for name, spec in python_contract_details().items()
    }


def validate_contract(
    documented: dict[str, dict[str, object]],
    java: dict[str, dict[str, dict[str, object]]],
    python: dict[str, dict[str, dict[str, object]]],
) -> list[str]:
    errors: list[str] = []
    if set(java) != set(documented):
        errors.append(f"Java 工具集合不一致: {sorted(java)} != {sorted(documented)}")
    if set(python) != set(documented):
        errors.append(f"Python 工具集合不一致: {sorted(python)} != {sorted(documented)}")
    for name, spec in documented.items():
        documented_params = spec["parameters"]
        for label, actual in (("Java", java.get(name, {}).get("parameters", {})),
                              ("Python", python.get(name, {}).get("parameters", {}))):
            if set(actual) != set(documented_params):
                errors.append(
                    f"{label}.{name} 参数集合不一致: {sorted(actual)} != {sorted(documented_params)}"
                )
                continue
            for param_name, expected in documented_params.items():
                got = actual[param_name]
                if got["type"] != expected["type"]:
                    errors.append(
                        f"{label}.{name}.{param_name} 类型不一致: {got['type']} != {expected['type']}"
                    )
                if bool(got["required"]) != bool(expected.get("required", False)):
                    errors.append(
                        f"{label}.{name}.{param_name} required 不一致: "
                        f"{got['required']} != {expected.get('required', False)}"
                    )
    return errors


def main() -> None:
    contract = json.loads(CONTRACT.read_text("utf-8"))
    documented = contract["tools"]
    java = java_contract_details()
    python = python_contract_details()
    errors = validate_contract(documented, java, python)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        sys.exit(1)
    printable = {
        name: {
            parameter: spec["type"]
            for parameter, spec in spec_data["parameters"].items()
        }
        for name, spec_data in documented.items()
    }
    print(json.dumps({
        "status": "ok",
        "source": str(CONTRACT),
        "tools": printable,
        "checks": ["names", "parameterTypes", "required"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()