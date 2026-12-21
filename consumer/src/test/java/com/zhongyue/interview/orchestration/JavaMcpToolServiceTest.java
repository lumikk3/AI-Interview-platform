package com.zhongyue.interview.orchestration;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

import com.zhongyue.interview.analysis.EvaluationResultValidator;
import com.zhongyue.interview.coding.CodeJudgeService;
import com.zhongyue.interview.coding.CodeQuestionEntity;
import com.zhongyue.interview.coding.CodeQuestionRepository;
import com.zhongyue.interview.coding.CodingSessionEntity;
import com.zhongyue.interview.coding.CodingSessionRepository;
import com.zhongyue.interview.practice.repository.PracticeSessionRepository;
import com.zhongyue.interview.practice.service.PracticeQuestionCatalog;
import com.zhongyue.interview.quota.ModelCallGuard;
import com.zhongyue.interview.quota.ModelLease;
import com.zhongyue.interview.resume.ResumeEntity;
import com.zhongyue.interview.resume.ResumeLibraryRepository;
import org.mockito.Mockito;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class JavaMcpToolServiceTest {

    @Test
    void questionStemIsLimitedTo300Characters() {
        String clipped = JavaMcpToolService.truncate("题".repeat(350), 300);

        assertEquals(300, clipped.length());
        assertTrue(clipped.endsWith("…"));
    }

    @Test
    void resumeChunkIsLimitedTo600Characters() {
        String clipped = JavaMcpToolService.truncate("历".repeat(700), 600);

        assertEquals(600, clipped.length());
        assertTrue(clipped.endsWith("…"));
    }

    @Test
    void slowToolReturnsGatewayTimeout() {
        JavaMcpToolService service = new JavaMcpToolService(
                null, null, null, null, null, null, null, null, 4200, 500);
        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.withTimeout(() -> {
                    Thread.sleep(2000);
                    return "late";
                }));

        assertEquals(HttpStatus.GATEWAY_TIMEOUT, exception.getStatusCode());
    }

    @Test
    void chineseQueryTokensIncludeBigramsForRecall() {
        List<String> tokens = JavaMcpToolService.queryTokens("请介绍一次幂等设计");
        assertTrue(tokens.contains("幂等"));
        assertTrue(tokens.size() <= 24);
    }

    @Test
    void questionPointsAreLimitedToThree() {
        List<String> points = JavaMcpToolService.extractPoints(
                "第一点需要足够长；第二点需要足够长；第三点需要足够长；第四点需要足够长");

        assertEquals(3, points.size());
        assertFalse(points.get(0).contains("第二点"));
    }

    @Test
    void resumeSearchOnlyUsesOwnerScopedRepositoryLookup() {
        ResumeLibraryRepository resumes = Mockito.mock(ResumeLibraryRepository.class);
        ResumeEntity resume = new ResumeEntity();
        resume.setTitle("resume.pdf");
        resume.setFileName("resume.pdf");
        resume.setRawText("负责高并发订单系统；使用唯一键与状态机保证幂等");
        Mockito.when(resumes.findAllByOwnerIdOrderByUpdatedAtDesc("owner-a"))
                .thenReturn(List.of(resume));
        JavaMcpToolService service = new JavaMcpToolService(
                null, null, null, null, null, resumes, null, null, 4200, 500);

        var result = service.searchResumeChunks("owner-a", "resume.pdf", "幂等", 3);

        assertEquals(1, ((List<?>) result.get("chunks")).size());
        Mockito.verify(resumes).findAllByOwnerIdOrderByUpdatedAtDesc("owner-a");
        Mockito.verify(resumes, Mockito.never()).findAllByOwnerIdOrderByUpdatedAtDesc("owner-b");
    }

    @Test
    void toolPayloadIsCappedToConfiguredBudget() {
        JavaMcpToolService service = new JavaMcpToolService(
                null, null, null, null, null, null, null, null, 4200, 500);
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("status", "ok");
        payload.put("stdout", "输".repeat(5000));
        payload.put("stderr", "错".repeat(5000));
        payload.put("compileOutput", "编".repeat(5000));

        Map<String, Object> capped = service.capPayload(payload);

        int total = capped.entrySet().stream()
                .mapToInt(entry -> entry.getKey().length() + String.valueOf(entry.getValue()).length())
                .sum();
        assertTrue(total <= 4200, "tool payload must respect 4200-char budget, was " + total);
        assertTrue(((String) capped.get("stdout")).endsWith("…"));
    }

    @Test
    void judgeLeaseDenialPreventsSandboxExecution() {
        CodingSessionRepository sessions = Mockito.mock(CodingSessionRepository.class);
        CodeQuestionRepository questions = Mockito.mock(CodeQuestionRepository.class);
        CodeJudgeService judge = Mockito.mock(CodeJudgeService.class);
        ModelCallGuard guard = Mockito.mock(ModelCallGuard.class);
        ModelLease denied = new ModelLease(false, 1, 1, 1, 0, Instant.now(), "额度已用尽", null);
        Mockito.when(guard.tryAcquire("owner-a", "MCP代码判题")).thenReturn(denied);
        UUID sessionId = UUID.randomUUID();
        UUID questionId = UUID.randomUUID();
        CodingSessionEntity session = new CodingSessionEntity();
        session.setId(sessionId);
        CodeQuestionEntity question = new CodeQuestionEntity();
        question.setId(questionId);
        question.setSessionId(sessionId);
        Mockito.when(sessions.findByIdAndOwnerId(sessionId, "owner-a")).thenReturn(Optional.of(session));
        Mockito.when(questions.findById(questionId)).thenReturn(Optional.of(question));
        JavaMcpToolService service = new JavaMcpToolService(
                null, null, sessions, questions, judge, null, null, guard, 4200, 500);

        var exception = assertThrows(ResponseStatusException.class,
                () -> service.runCodeJudge("owner-a", sessionId.toString(), questionId.toString(),
                        null, "class Main {}", false));

        assertEquals(HttpStatus.TOO_MANY_REQUESTS, exception.getStatusCode());
        Mockito.verifyNoInteractions(judge);
    }}


