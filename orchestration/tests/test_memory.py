"""三层记忆压缩的确定性测试。"""
from __future__ import annotations

from app.memory import build_memory


def _turn(index: int, answer: str | None = None) -> dict[str, str]:
    return {
        "question": f"第{index}轮问题",
        "answer": answer if answer is not None else f"第{index}轮回答。这里有一句可引用的原话{index}。",
    }


def test_six_old_turns_are_compressed_into_two_groups_and_three_kept():
    turns = [_turn(index) for index in range(1, 10)]
    memory = build_memory(turns, ["系统设计", "性能优化", "表达结构"])

    assert memory.kept_turns == 3
    assert memory.compressed_groups == 2
    assert "[压缩第1-3轮]" in memory.history_text
    assert "[压缩第4-6轮]" in memory.history_text
    assert "[第7轮]" in memory.history_text
    assert "[第9轮]" in memory.history_text
    assert "长期弱项 Top3：系统设计；性能优化；表达结构" == memory.long_term_text


def test_each_compressed_group_keeps_one_verbatim_quote():
    turns = [
        _turn(1, "第一轮很短。这一句是候选人原话，应该被保留下来。"),
        _turn(2, "第二轮回答。"),
        _turn(3, "第三轮回答。"),
        _turn(4, "第四轮回答。"),
    ]
    memory = build_memory(turns)
    assert "这一句是候选人原话，应该被保留下来。" in memory.history_text
    # 最近 3 轮保留原话，不进入压缩组
    assert memory.compressed_groups == 1
    assert "第四轮回答。" in memory.history_text


def test_no_turns_and_no_weakness_still_render_stable_text():
    memory = build_memory([], [])
    assert "（还没有可参考的问答）" in memory.history_text
    assert memory.long_term_text == ""
    assert memory.kept_turns == 0
    assert memory.compressed_groups == 0


def test_weakness_is_capped_at_three_and_not_invented():
    memory = build_memory([], ["a", "b", "c", "d"])
    assert memory.long_term_text.count("；") == 2
    assert "d" not in memory.long_term_text
    assert build_memory([], []).long_term_text == ""