package com.zhongyue.interview.orchestration;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.zhongyue.interview.analysis.EvaluationResultValidator;
import com.zhongyue.interview.practice.followup.PracticeFollowUpContext;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Flow;
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.doReturn;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/** Java 外层预算与 Python 边界字段的契约测试。 */
class PythonOrchestratorAdapterTest {

    @Test
    void sendsOwnerIdAndSessionFieldsToPythonDecisionApi() throws Exception {
        HttpClient http = mock(HttpClient.class);
        HttpResponse<String> response = mockResponse("""
                {"operation":"follow_up","threadId":"session-1:1",
                 "followUp":{"followUp":"请补充具体指标","reason":"缺少量化证据"}}
                """);
        doReturn(response).when(http).send(any(HttpRequest.class), any());

        var context = new PracticeFollowUpContext(
                "后端工程师", "高并发", "如何做幂等？",
                List.of(new PracticeFollowUpContext.Turn("如何做幂等？", "我会使用唯一键和状态机保证重复请求不会重复执行。")),
                1, "owner-1", "session-1", "answer-1", "resume.pdf");

        adapter(http).followUp(context);

        ArgumentCaptor<HttpRequest> request = ArgumentCaptor.forClass(HttpRequest.class);
        verify(http).send(request.capture(), any());
        String body = readBody(request.getValue());
        assertTrue(body.contains("\"ownerId\":\"owner-1\""));
        assertTrue(body.contains("\"sessionId\":\"session-1\""));
        assertTrue(body.contains("\"threadId\":\"session-1:1\""));
    }

    @Test
    void enforcesJavaOuterBudgetWhenPythonDoesNotRespond() throws Exception {
        HttpClient http = mock(HttpClient.class);
        doAnswer(invocation -> {
            Thread.sleep(2000);
            return mockResponse("{}");
        }).when(http).send(any(HttpRequest.class), any());

        var context = new PracticeFollowUpContext(
                "后端工程师", "高并发", "如何做幂等？",
                List.of(new PracticeFollowUpContext.Turn("如何做幂等？", "这是一段足够长的回答。")),
                1, "owner-1", "session-1", "answer-1", null);

        var exception = assertThrows(IllegalStateException.class, () -> adapter(http).followUp(context));
        assertTrue(exception.getMessage().contains("Java 外层"));
    }

    private PythonOrchestratorAdapter adapter(HttpClient client) {
        return new PythonOrchestratorAdapter(
                client, new ObjectMapper(), new EvaluationResultValidator(new ObjectMapper()),
                "http://127.0.0.1:8090", 1000, 500, "python-test", "v1");
    }

    private static HttpResponse<String> mockResponse(String body) {
        @SuppressWarnings("unchecked")
        HttpResponse<String> response = mock(HttpResponse.class);
        when(response.statusCode()).thenReturn(200);
        when(response.body()).thenReturn(body);
        return response;
    }

    private static String readBody(HttpRequest request) throws Exception {
        HttpRequest.BodyPublisher publisher = request.bodyPublisher().orElseThrow();
        StringBuilder result = new StringBuilder();
        CountDownLatch done = new CountDownLatch(1);
        publisher.subscribe(new Flow.Subscriber<>() {
            @Override
            public void onSubscribe(Flow.Subscription subscription) {
                subscription.request(Long.MAX_VALUE);
            }

            @Override
            public void onNext(ByteBuffer item) {
                byte[] bytes = new byte[item.remaining()];
                item.get(bytes);
                result.append(new String(bytes, StandardCharsets.UTF_8));
            }

            @Override
            public void onError(Throwable throwable) {
                done.countDown();
            }

            @Override
            public void onComplete() {
                done.countDown();
            }
        });
        assertTrue(done.await(2, TimeUnit.SECONDS));
        return result.toString();
    }
}
