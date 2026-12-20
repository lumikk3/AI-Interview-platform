"""三层记忆的确定性压缩。

- 短期：当前轮问答原话；
- 中期：每 3 轮压缩一次，每组保留 1 句候选人原话；
- 长期：weaknessTop3，由 Java 业务数据供给，Python 只接收、不计算、不落库。

全部是本地字符串处理，不调用模型，不写 checkpoint 之外的任何存储。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

SENTENCE_SPLIT = re.compile(r"(?<=[。！？!?；;\n])")


@dataclass(frozen=True)
class MemoryView:
    history_text: str
    kept_turns: int
    compressed_groups: int
    long_term_text: str

    def trace_payload(self) -> dict[str, int | str]:
        return {
            "keptTurns": self.kept_turns,
            "compressedGroups": self.compressed_groups,
            "longTermItems": 0 if not self.long_term_text else len(self.long_term_text.split("；")),
            "historyChars": len(self.history_text),
        }


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _one_sentence(answer: str, max_chars: int = 120) -> str:
    """从回答里取一句最长但不超过 max_chars 的原话；绝不改写原句。"""
    answer = _text(answer)
    if not answer:
        return "（无回答）"
    candidates = [part.strip() for part in SENTENCE_SPLIT.split(answer) if part.strip()]
    fitting = [part for part in candidates if len(part) <= max_chars]
    if fitting:
        return max(fitting, key=len)
    return answer[:max_chars]


def _format_turn(turn: dict[str, Any], index: int) -> str:
    question = _text(turn.get("question"))[:200]
    answer = _text(turn.get("answer"))[:600]
    return f"[第{index + 1}轮] 问：{question}\n答：{answer}"


def _group_summary(group: list[dict[str, Any]], start: int, end: int, quote_chars: int) -> str:
    questions = "；".join(_text(turn.get("question"))[:60] for turn in group)
    quote = _one_sentence(
        max((_text(turn.get("answer")) for turn in group), key=len, default=""),
        max_chars=quote_chars,
    )
    return f"[压缩第{start}-{end}轮] 问：{questions}；保留原话：{quote}"


def build_memory(
    turns: list[dict[str, Any]] | None,
    weakness_top3: list[str] | None = None,
    *,
    keep_last: int = 3,
    group_size: int = 3,
    quote_chars: int = 120,
) -> MemoryView:
    """构造短期原话 + 中期压缩 + 长期弱项的 Prompt 片段。"""
    normalized = [
        {"question": _text(turn.get("question")), "answer": _text(turn.get("answer"))}
        for turn in (turns or [])
        if isinstance(turn, dict)
    ]
    kept = normalized[-keep_last:] if keep_last > 0 else []
    older = normalized[:-keep_last] if keep_last > 0 else normalized

    lines: list[str] = []
    compressed_groups = 0
    for offset in range(0, len(older), group_size):
        group = older[offset:offset + group_size]
        if not group:
            continue
        start = offset + 1
        end = offset + len(group)
        lines.append(_group_summary(group, start, end, quote_chars))
        compressed_groups += 1

    if kept:
        lines.extend(_format_turn(turn, len(older) + index) for index, turn in enumerate(kept))
    if not lines:
        lines.append("（还没有可参考的问答）")

    weaknesses = [_text(item)[:120] for item in (weakness_top3 or []) if _text(item)]
    long_term = "长期弱项 Top3：" + "；".join(weaknesses[:3]) if weaknesses else ""
    return MemoryView(
        history_text="\n".join(lines),
        kept_turns=len(kept),
        compressed_groups=compressed_groups,
        long_term_text=long_term,
    )