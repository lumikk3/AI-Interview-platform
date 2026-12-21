package com.zhongyue.interview.orchestration;

import com.zhongyue.interview.analysis.EvaluationOutcome;
import com.zhongyue.interview.analysis.EvaluationProvenance;
import com.zhongyue.interview.analysis.EvaluationProvider;
import com.zhongyue.interview.analysis.EvaluationRequest;
import com.zhongyue.interview.analysis.EvaluationResult;
import com.zhongyue.interview.analysis.EvaluationResultValidator;
import com.zhongyue.interview.practice.followup.PracticeFollowUpContext;
import com.zhongyue.interview.practice.followup.PracticeFollowUpProvider;
import com.zhongyue.interview.practice.followup.PracticeFollowUpResult;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Primary;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/**
 * Java -> Python 内部 HTTP 适配器。
 *
 * 开关关闭时该 bean 不存在，原 SpringAiPracticeFollowUpProvider /
 * SpringAiEvaluationProvider 保持原路径，这是可回滚的灰度边界。
 */
@Component
@Primary
@ConditionalOnProperty(name = "practice.orchestrator.enabled", havingValue = "true")
public class PythonOrchestratorAdapter implements PracticeFollowUpProvider, EvaluationProvider {

    private final HttpClient http;
    private final ObjectMapper objectMapper;
    private final EvaluationResultValidator validator;
    private final String baseUrl;
    private final Duration requestTimeout;
    private final Duration readTimeout;
    private final String pythonModel;
    private final String promptVersion;

    PythonOrchestratorAdapter(
            HttpClient http,
            ObjectMapper objectMapper,
            EvaluationResultValidator validator,
            String baseUrl,
            long requestTimeoutMs,
            long readTimeoutMs,
            String pythonModel,
            String promptVersion) {
        this.http = http;
        this.objectMapper = objectMapper;
        this.validator = validator;
        this.baseUrl = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        this.requestTimeout = Duration.ofMillis(Math.max(1000, requestTimeoutMs));
        this.readTimeout = Duration.ofMillis(Math.max(500, Math.min(readTimeoutMs, requestTimeoutMs - 1)));
        this.pythonModel = pythonModel;
        this.promptVersion = promptVersion;
    }

    @Autowired
    public PythonOrchestratorAdapter(
            ObjectMapper objectMapper,
            EvaluationResultValidator validator,
            @Value("${practice.orchestrator.url:http://127.0.0.1:8090}") String baseUrl,
            @Value("${practice.orchestrator.connect-timeout-ms:800}") long connectTimeoutMs,
            @Value("${practice.orchestrator.request-timeout-ms:5000}") long requestTimeoutMs,
            @Value("${practice.orchestrator.read-timeout-ms:3500}") long readTimeoutMs,
            @Value("${practice.orchestrator.model:python-langgraph}") String pythonModel,
            @Value("${practice.orchestrator.prompt-version:follow-up-v1+evaluate-v1}") String promptVersion) {
        this(HttpClient.newBuilder()
                .connectTimeout(Duration.ofMillis(Math.max(100, connectTimeoutMs)))
                .build(),
                objectMapper, validator, baseUrl, requestTimeoutMs, readTimeoutMs, pythonModel, promptVersion);
    }

    @Override
    public PracticeFollowUpResult followUp(PracticeFollowUpContext context) {
        Map<String, Object> followUp = new LinkedHashMap<>();
        followUp.put("role", blank(context.role()));
        followUp.put("jobDescription", blank(context.jobDescription()));
        followUp.put("rootQuestion", blank(context.rootQuestion()));
        followUp.put("round", context.round());
        followUp.put("ownerId", blank(context.ownerId()));
        followUp.put("sessionId", blank(context.sessionId()));
        followUp.put("answerId", blank(context.answerId()));
        followUp.put("resumeName", context.resumeName());
        followUp.put("weaknessTop3", context.weaknessTop3() == null ? List.of() : context.weaknessTop3());
        followUp.put("turns", context.turns() == null ? List.of() : context.turns().stream()
                .map(turn -> Map.of("question", blank(turn.question()), "answer", blank(turn.answer())))
                .toList());
        Map<String, Object> response = call("follow_up", followUp, null,
                threadId(context.sessionId(), context.answerId(), context.round()));
        if (response.get("followUp") == null) return new PracticeFollowUpResult(null, "Python 编排未返回追问决策");
        Map<?, ?> decision = objectMapper.convertValue(response.get("followUp"), Map.class);
        return new PracticeFollowUpResult(text(decision.get("followUp")), text(decision.get("reason")));
    }

    @Override
    public EvaluationOutcome evaluate(EvaluationRequest request) {
        Map<String, Object> evaluation = new LinkedHashMap<>();
        evaluation.put("role", blank(request.role()));
        evaluation.put("jobDescription", blank(request.jobDescription()));
        evaluation.put("questionId", blank(request.questionId()));
        evaluation.put("questionText", blank(request.questionText()));
        evaluation.put("transcript", blank(request.transcript()));
        evaluation.put("durationSeconds", request.durationSeconds());
        evaluation.put("ownerId", blank(request.ownerId()));
        evaluation.put("sessionId", blank(request.sessionId()));
        evaluation.put("answerId", blank(request.answerId()));
        Map<String, Object> response = call("evaluate", null, evaluation,
                threadId(request.sessionId(), request.answerId(), 0));
        Object structured = response.get("evaluation");
        if (structured == null) throw new IllegalStateException("Python 编排未返回评分结果");
        try {
            EvaluationResult result = objectMapper.convertValue(structured, EvaluationResult.class);
            // Python schema 先快速失败；Java 现有 validator 是最终兜底，防止跨语言漂移。
            validator.validate(result, request.transcript());
            Object raw = response.get("rawResponse");
            return new EvaluationOutcome(result, raw == null ? objectMapper.writeValueAsString(structured) : raw.toString());
        } catch (Exception exception) {
            throw new IllegalStateException("Python 评分结果未通过 Java 契约校验", exception);
        }
    }

    @Override
    public String modelName() {
        return pythonModel;
    }

    @Override
    public EvaluationProvenance provenance() {
        return new EvaluationProvenance(pythonModel, pythonModel, promptVersion);
    }

    private Map<String, Object> call(String operation, Map<String, Object> followUp,
                                     Map<String, Object> evaluation, String threadId) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("operation", operation);
        body.put("threadId", threadId);
        if (followUp != null) body.put("followUp", followUp);
        if (evaluation != null) body.put("evaluation", evaluation);
        try {
            String json = objectMapper.writeValueAsString(body);
            HttpRequest request = HttpRequest.newBuilder(URI.create(baseUrl + "/v1/decisions"))
                    .timeout(readTimeout)
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(json))
                    .build();
            HttpResponse<String> response = CompletableFuture.supplyAsync(() -> {
                        try {
                            return http.send(request, HttpResponse.BodyHandlers.ofString());
                        } catch (IOException exception) {
                            throw new java.util.concurrent.CompletionException(exception);
                        } catch (InterruptedException exception) {
                            Thread.currentThread().interrupt();
                            throw new java.util.concurrent.CompletionException(exception);
                        }
                    })
                    .get(requestTimeout.toMillis(), TimeUnit.MILLISECONDS);
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                throw new IllegalStateException("Python 编排返回 HTTP " + response.statusCode());
            }
            return objectMapper.readValue(response.body(), new TypeReference<>() { });
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Python 编排调用被中断", exception);
        } catch (TimeoutException exception) {
            throw new IllegalStateException("Python 编排超过 Java 外层 5 秒预算", exception);
        } catch (ExecutionException exception) {
            Throwable cause = exception.getCause();
            if (cause instanceof java.util.concurrent.CompletionException && cause.getCause() != null) {
                cause = cause.getCause();
            }
            if (cause instanceof InterruptedException) Thread.currentThread().interrupt();
            throw new IllegalStateException("Python 编排调用失败", cause);
        } catch (IOException exception) {
            throw new IllegalStateException("Python 编排调用失败", exception);
        }
    }

    private static String threadId(String sessionId, String answerId, int round) {
        if (sessionId == null || sessionId.isBlank()) {
            return "answer:" + Integer.toHexString(String.valueOf(answerId).hashCode()) + ":" + round;
        }
        return sessionId + ":" + round;
    }

    private static String blank(String value) { return value == null ? "" : value; }

    private static String text(Object value) { return value == null ? null : value.toString(); }
}




