package com.zhongyue.interview.orchestration;

import org.junit.jupiter.api.Test;
import org.springaicommunity.mcp.annotation.McpTool;
import org.springaicommunity.mcp.annotation.McpToolParam;

import java.lang.reflect.Method;
import java.lang.reflect.Parameter;
import java.util.Arrays;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

import static org.junit.jupiter.api.Assertions.assertEquals;

class JavaMcpToolsContractTest {

    @Test
    void mcpToolNamesAndParameterNamesMatchPythonContract() throws Exception {
        Map<String, Set<String>> expected = Map.of(
                "search_question_bank", Set.of("ownerId", "query", "limit"),
                "run_code_judge", Set.of("ownerId", "sessionId", "questionId", "language", "source", "visibleOnly"),
                "search_resume_chunks", Set.of("ownerId", "resumeName", "query", "limit"));

        Map<String, Set<String>> actual = Arrays.stream(JavaMcpTools.class.getDeclaredMethods())
                .filter(method -> method.isAnnotationPresent(McpTool.class))
                .collect(Collectors.toMap(
                        method -> method.getAnnotation(McpTool.class).name(),
                        method -> Arrays.stream(method.getParameters())
                                .filter(parameter -> parameter.isAnnotationPresent(McpToolParam.class))
                                .map(Parameter::getName)
                                .collect(Collectors.toSet())));

        assertEquals(expected, actual);
    }

    @Test
    void requiredOwnerIdIsExplicitOnEveryTool() throws Exception {
        for (Method method : JavaMcpTools.class.getDeclaredMethods()) {
            if (!method.isAnnotationPresent(McpTool.class)) continue;
            McpToolParam owner = Arrays.stream(method.getParameters())
                    .filter(parameter -> parameter.getName().equals("ownerId"))
                    .findFirst()
                    .orElseThrow()
                    .getAnnotation(McpToolParam.class);
            assertEquals(true, owner.required());
        }
    }

    @Test
    void ownerPropagationConstructorsRemainBackwardCompatible() {
        var legacyEvaluation = new com.zhongyue.interview.analysis.EvaluationRequest(
                "role", "jd", "q", "question", "answer", 30);
        var enrichedEvaluation = new com.zhongyue.interview.analysis.EvaluationRequest(
                "role", "jd", "q", "question", "answer", 30,
                "owner", "session", "answer");
        assertEquals(null, legacyEvaluation.ownerId());
        assertEquals("owner", enrichedEvaluation.ownerId());

        var legacyFollowUp = new com.zhongyue.interview.practice.followup.PracticeFollowUpContext(
                "role", "jd", "question", java.util.List.of(), 1);
        var enrichedFollowUp = new com.zhongyue.interview.practice.followup.PracticeFollowUpContext(
                "role", "jd", "question", java.util.List.of(), 1,
                "owner", "session", "answer", "resume.pdf");
        assertEquals(null, legacyFollowUp.ownerId());
        assertEquals("owner", enrichedFollowUp.ownerId());
    }
}

