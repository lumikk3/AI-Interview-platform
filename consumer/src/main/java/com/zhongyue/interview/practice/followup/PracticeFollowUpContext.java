package com.zhongyue.interview.practice.followup;

import java.util.List;

/**
 * 一次"要不要追问"的判断需要的全部上下文。
 *
 * ownerId / sessionId / answerId / resumeName 是灰度迁移到 Python 后的边界字段：
 * Python 只拿这一轮做决策，不把会话、题目或报告复制成第二套业务状态。
 */
public record PracticeFollowUpContext(
        String role,
        String jobDescription,
        String rootQuestion,
        List<Turn> turns,
        int round,
        String ownerId,
        String sessionId,
        String answerId,
        String resumeName,
        List<String> weaknessTop3) {

    public PracticeFollowUpContext(String role, String jobDescription, String rootQuestion,
                                   List<Turn> turns, int round) {
        this(role, jobDescription, rootQuestion, turns, round, null, null, null, null, List.of());
    }

    public PracticeFollowUpContext(String role, String jobDescription, String rootQuestion,
                                   List<Turn> turns, int round, String sessionId,
                                   String answerId, String resumeName) {
        this(role, jobDescription, rootQuestion, turns, round, null, sessionId, answerId, resumeName, List.of());
    }

    public PracticeFollowUpContext(String role, String jobDescription, String rootQuestion,
                                   List<Turn> turns, int round, String ownerId, String sessionId,
                                   String answerId, String resumeName) {
        this(role, jobDescription, rootQuestion, turns, round, ownerId, sessionId, answerId, resumeName, List.of());
    }

    /** 一轮问答：问题 + 候选人的回答（语音转写，可能为空）。 */
    public record Turn(String question, String answer) { }

    public String renderTurns() {
        if (turns == null || turns.isEmpty()) return "（还没有可参考的问答）";
        StringBuilder rendered = new StringBuilder();
        for (int index = 0; index < turns.size(); index++) {
            Turn turn = turns.get(index);
            String label = index == 0 ? "[原题]" : "[第 " + index + " 次追问]";
            if (!rendered.isEmpty()) rendered.append('\n');
            rendered.append(label).append('\n')
                    .append("问：").append(blank(turn.question())).append('\n')
                    .append("答：").append(blank(turn.answer()));
        }
        return rendered.toString();
    }

    private static String blank(String value) {
        return value == null || value.isBlank() ? "（没有内容）" : value.strip();
    }
}
