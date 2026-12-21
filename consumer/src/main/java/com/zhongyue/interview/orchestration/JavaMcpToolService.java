package com.zhongyue.interview.orchestration;

import com.zhongyue.interview.analysis.EvaluationResult;
import com.zhongyue.interview.analysis.EvaluationResultValidator;
import com.zhongyue.interview.coding.CodeJudgeService;
import com.zhongyue.interview.coding.CodeQuestionEntity;
import com.zhongyue.interview.coding.CodeQuestionRepository;
import com.zhongyue.interview.coding.CodingSessionEntity;
import com.zhongyue.interview.coding.CodingSessionRepository;
import com.zhongyue.interview.coding.dto.JudgeOutcome;
import com.zhongyue.interview.practice.dto.PracticeQuestion;
import com.zhongyue.interview.practice.entity.PracticeSessionEntity;
import com.zhongyue.interview.practice.repository.PracticeSessionRepository;
import com.zhongyue.interview.practice.service.PracticeQuestionCatalog;
import com.zhongyue.interview.quota.ModelCallGuard;
import com.zhongyue.interview.quota.ModelLease;
import com.zhongyue.interview.resume.ResumeEntity;
import com.zhongyue.interview.resume.ResumeLibraryRepository;
import com.zhongyue.interview.util.LogSanitizer;
import jakarta.annotation.PreDestroy;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/**
 * Java MCP server 的业务工具实现。
 *
 * 查询都以 owner 为边界，工具输出在这里裁剪。Python 只拿检索片段或判题摘要，
 * 不复制题库、简历、报告等业务数据。
 */
@Service
public class JavaMcpToolService {

    private final PracticeSessionRepository practiceSessions;
    private final PracticeQuestionCatalog questionCatalog;
    private final CodingSessionRepository codingSessions;
    private final CodeQuestionRepository codeQuestions;
    private final CodeJudgeService judge;
    private final ResumeLibraryRepository resumes;
    private final EvaluationResultValidator evaluationValidator;
    private final ModelCallGuard modelCalls;
    private final int maxContextChars;
    private final long toolTimeoutMs;
    private final ExecutorService toolExecutor;

    public JavaMcpToolService(
            PracticeSessionRepository practiceSessions,
            PracticeQuestionCatalog questionCatalog,
            CodingSessionRepository codingSessions,
            CodeQuestionRepository codeQuestions,
            CodeJudgeService judge,
            ResumeLibraryRepository resumes,
            EvaluationResultValidator evaluationValidator,
            ModelCallGuard modelCalls,
            @Value("${practice.orchestrator.tool-output-max-chars:4200}") int maxContextChars,
            @Value("${practice.orchestrator.tool-timeout-ms:1500}") long toolTimeoutMs) {
        this.practiceSessions = practiceSessions;
        this.questionCatalog = questionCatalog;
        this.codingSessions = codingSessions;
        this.codeQuestions = codeQuestions;
        this.judge = judge;
        this.resumes = resumes;
        this.evaluationValidator = evaluationValidator;
        this.modelCalls = modelCalls;
        this.maxContextChars = Math.max(800, maxContextChars);
        this.toolTimeoutMs = Math.max(500, toolTimeoutMs);
        this.toolExecutor = Executors.newFixedThreadPool(4, runnable -> {
            Thread thread = new Thread(runnable, "java-mcp-tool");
            thread.setDaemon(true);
            return thread;
        });
    }

    @PreDestroy
    void shutdownExecutor() {
        toolExecutor.shutdownNow();
    }

    /** 题库检索返回最多 5 条，题干 <=300 字、要点 <=3 条；和判题一样受 1.5s 硬超时保护。 */
    public Map<String, Object> searchQuestionBank(String ownerId, String query, int limit) {
        if (ownerId == null || ownerId.isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "ownerId is required");
        }
        return withTimeout(() -> searchQuestionBankInternal(ownerId, query, limit));
    }

    private Map<String, Object> searchQuestionBankInternal(String ownerId, String query, int limit) {
        if (query == null || query.isBlank()) return Map.of("items", List.of());
        List<PracticeQuestion> all = practiceSessions.findAllByOwnerIdOrderByCreatedAtDesc(ownerId).stream()
                .limit(20)
                .flatMap(session -> safeQuestions(session).stream())
                .filter(question -> !PracticeQuestionCatalog.isFollowUp(question))
                .toList();
        String needle = query.toLowerCase(Locale.ROOT);
        List<Map<String, Object>> items = all.stream()
                .map(question -> Map.entry(question, score(needle, question.text())))
                .filter(entry -> entry.getValue() > 0)
                .sorted(Map.Entry.<PracticeQuestion, Integer>comparingByValue(Comparator.reverseOrder()))
                .limit(Math.max(1, Math.min(limit, 5)))
                .map(entry -> {
                    PracticeQuestion question = entry.getKey();
                    Map<String, Object> item = new LinkedHashMap<>();
                    item.put("id", question.id());
                    item.put("stem", truncate(question.text(), 300));
                    item.put("points", extractPoints(question.text()).stream()
                            .limit(3).map(point -> truncate(point, 60)).toList());
                    item.put("score", entry.getValue());
                    return item;
                })
                .toList();
        return Map.of("items", items);
    }

    /** 唯一有副作用的工具：执行沙箱判题，并受租约与硬超时保护。 */
    public JudgeOutcome runCodeJudge(String ownerId, String sessionId, String questionId,
                                     String language, String source, boolean visibleOnly) {
        if (ownerId == null || ownerId.isBlank() || sessionId == null || sessionId.isBlank()
                || questionId == null || questionId.isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                    "ownerId/sessionId/questionId are required");
        }
        CodingSessionEntity session = codingSessions.findByIdAndOwnerId(UUID.fromString(sessionId), ownerId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Coding session not found"));
        CodeQuestionEntity question = codeQuestions.findById(UUID.fromString(questionId))
                .filter(item -> item.getSessionId().equals(session.getId()))
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Question not found"));
        if (language != null && !language.isBlank() && question.getLanguage() != null
                && !language.equalsIgnoreCase(question.getLanguage())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Language does not match question");
        }
        try (ModelLease lease = modelCalls.tryAcquire(ownerId, "MCP代码判题")) {
            if (!lease.allowed()) {
                throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS, lease.reason());
            }
            return withTimeout(() -> judge.judge(question, source, visibleOnly));
        }
    }

    /** 简历分块检索：仅按 owner 与简历标题定位，返回最多 3 段；同样受硬超时保护。 */
    public Map<String, Object> searchResumeChunks(String ownerId, String resumeName, String query, int limit) {
        if (ownerId == null || ownerId.isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "ownerId is required");
        }
        return withTimeout(() -> searchResumeChunksInternal(ownerId, resumeName, query, limit));
    }

    private Map<String, Object> searchResumeChunksInternal(String ownerId, String resumeName,
                                                           String query, int limit) {
        List<ResumeEntity> candidates = resumes.findAllByOwnerIdOrderByUpdatedAtDesc(ownerId).stream()
                .filter(resume -> resumeName == null || resumeName.isBlank()
                        || resumeName.equals(resume.getTitle()) || resumeName.equals(resume.getFileName()))
                .toList();
        List<Map<String, Object>> chunks = new ArrayList<>();
        String needle = query == null ? "" : query.toLowerCase(Locale.ROOT);
        for (ResumeEntity resume : candidates) {
            for (String chunk : chunk(resume.getRawText())) {
                int chunkScore = score(needle, chunk);
                if (chunkScore > 0) chunks.add(Map.of("text", truncate(chunk, 600), "score", chunkScore));
            }
        }
        return Map.of("chunks", chunks.stream()
                .sorted((left, right) -> Integer.compare((Integer) right.get("score"), (Integer) left.get("score")))
                .limit(Math.max(1, Math.min(limit, 3)))
                .toList());
    }

    /** 工具输出总预算：Python Prompt 只有 4200 token，不允许单个工具回包无限增长。 */
    public Map<String, Object> capPayload(Map<String, Object> payload) {
        Map<String, Object> capped = new LinkedHashMap<>(payload);
        int total = payloadChars(capped);
        while (total > maxContextChars) {
            String key = largestStringKey(capped);
            if (key == null) break;
            String value = String.valueOf(capped.get(key));
            int excess = total - maxContextChars;
            int target = Math.max(16, value.length() - excess);
            if (target >= value.length()) target = Math.max(16, value.length() / 2);
            capped.put(key, truncate(value, target));
            int updated = payloadChars(capped);
            if (updated >= total) break;
            total = updated;
        }
        return capped;
    }

    private static int payloadChars(Map<String, Object> payload) {
        int total = 0;
        for (Map.Entry<String, Object> entry : payload.entrySet()) {
            total += entry.getKey().length();
            total += String.valueOf(entry.getValue()).length();
        }
        return total;
    }

    private static String largestStringKey(Map<String, Object> payload) {
        String selected = null;
        int length = -1;
        for (Map.Entry<String, Object> entry : payload.entrySet()) {
            if (entry.getValue() instanceof String value && value.length() > length) {
                selected = entry.getKey();
                length = value.length();
            }
        }
        return selected;
    }

    /** 由 Java 侧做结构化评分的最终兜底。 */
    public EvaluationResult validateEvaluation(EvaluationResult result, String transcript) {
        return evaluationValidator.validate(result, transcript);
    }

    private List<PracticeQuestion> safeQuestions(PracticeSessionEntity session) {
        try {
            return questionCatalog.questions(session.getQuestionsJson());
        } catch (RuntimeException exception) {
            return List.of();
        }
    }

    private static int score(String query, String text) {
        if (text == null || text.isBlank() || query == null || query.isBlank()) return 0;
        String lower = text.toLowerCase(Locale.ROOT);
        int score = 0;
        for (String token : queryTokens(query)) {
            if (!token.isBlank() && lower.contains(token)) score += Math.min(4, token.length());
        }
        return score;
    }

    /** 中文没有空格，整句 contains 几乎永远匹配不到；用 2-gram 做保守召回。 */
    static List<String> queryTokens(String query) {
        List<String> tokens = new ArrayList<>();
        for (String part : query.toLowerCase(Locale.ROOT).split("\\s+|[,，。;；、|]")) {
            String value = part.strip();
            if (value.isEmpty()) continue;
            if (value.length() <= 2 || value.chars().allMatch(code -> code < 128)) {
                tokens.add(value);
                continue;
            }
            for (int index = 0; index + 2 <= value.length() && tokens.size() < 24; index++) {
                tokens.add(value.substring(index, index + 2));
            }
        }
        return tokens;
    }

    static List<String> extractPoints(String text) {
        if (text == null) return List.of();
        String normalized = text.replace("；", ";").replace("。", ".");
        List<String> points = new ArrayList<>();
        for (String part : normalized.split("[;\\n]|\\d+[.)、]")) {
            String value = part.strip();
            if (value.length() >= 6) points.add(value);
        }
        return points.stream().limit(3).toList();
    }

    private static List<String> chunk(String raw) {
        if (raw == null || raw.isBlank()) return List.of();
        List<String> chunks = new ArrayList<>();
        for (String paragraph : raw.replace("\r\n", "\n").split("\\n{2,}")) {
            String value = paragraph.strip();
            if (value.length() < 12) continue;
            for (int start = 0; start < value.length(); start += 600) {
                chunks.add(value.substring(start, Math.min(value.length(), start + 600)));
            }
        }
        return chunks;
    }

    static String truncate(String value, int max) {
        if (value == null || max <= 0) return "";
        String clean = value.strip();
        if (clean.length() <= max) return clean;
        return clean.substring(0, Math.max(0, max - 1)) + "…";
    }

    <T> T withTimeout(ThrowingSupplier<T> action) {
        var future = toolExecutor.submit(() -> {
            try {
                return action.get();
            } catch (Exception exception) {
                throw new ToolExecutionException(exception);
            }
        });
        try {
            return future.get(toolTimeoutMs, TimeUnit.MILLISECONDS);
        } catch (TimeoutException exception) {
            future.cancel(true);
            throw new ResponseStatusException(HttpStatus.GATEWAY_TIMEOUT, "MCP tool timed out", exception);
        } catch (ExecutionException exception) {
            if (exception.getCause() instanceof ToolExecutionException tool
                    && tool.getCause() instanceof ResponseStatusException status) {
                throw status;
            }
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "MCP tool failed", exception.getCause());
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new ResponseStatusException(HttpStatus.GATEWAY_TIMEOUT, "MCP tool interrupted", exception);
        }
    }

    @FunctionalInterface
    interface ThrowingSupplier<T> {
        T get() throws Exception;
    }

    private static final class ToolExecutionException extends RuntimeException {
        ToolExecutionException(Throwable cause) { super(cause); }
    }
}
