"""Prompt 模板与变量契约加载器。"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

PROMPT_ROOT = Path(__file__).resolve().parents[1] / "resources" / "prompt"


class PromptContractError(ValueError):
    """Prompt 模板或变量不符合仓库内契约。"""


@lru_cache(maxsize=8)
def load_prompt(domain: str, name: str, version: str = "v1") -> str:
    path = PROMPT_ROOT / domain / f"{name}.{version}.md"
    try:
        return path.read_text("utf-8")
    except FileNotFoundError as exc:
        raise PromptContractError(f"Prompt 模板不存在: {path}") from exc


def render_prompt(
    domain: str,
    name: str,
    variables: dict[str, Any],
    *,
    version: str = "v1",
) -> str:
    """校验 *.vars.json 后渲染模板；缺变量或类型不符时快速失败。"""
    contract_path = PROMPT_ROOT / domain / f"{name}.vars.json"
    try:
        contract = json.loads(contract_path.read_text("utf-8"))
    except FileNotFoundError as exc:
        raise PromptContractError(f"Prompt 变量契约不存在: {contract_path}") from exc

    missing = [key for key in contract.get("required", []) if key not in variables]
    if missing:
        raise PromptContractError(f"Prompt 缺少必需变量: {', '.join(missing)}")

    expected_types = contract.get("types", {})
    for key, expected in expected_types.items():
        if key not in variables:
            continue
        value = variables[key]
        if not _matches_type(value, expected):
            raise PromptContractError(
                f"Prompt 变量 {key} 类型应为 {expected}，实际为 {type(value).__name__}"
            )

    template = load_prompt(domain, name, version)
    try:
        return template.format(**variables)
    except KeyError as exc:
        raise PromptContractError(f"Prompt 缺少模板变量: {exc.args[0]}") from exc


def _matches_type(value: Any, expected: str) -> bool:
    if value is None:
        return expected.endswith("|null")
    base = expected.removesuffix("|null")
    if base == "string":
        return isinstance(value, str)
    if base == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if base == "array":
        return isinstance(value, list)
    if base == "object":
        return isinstance(value, dict)
    return True
