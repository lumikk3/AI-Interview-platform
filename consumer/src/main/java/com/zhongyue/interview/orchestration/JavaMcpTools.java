package com.zhongyue.interview.orchestration;

import org.springaicommunity.mcp.annotation.McpTool;
import org.springaicommunity.mcp.annotation.McpToolParam;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;

import java.util.LinkedHashMap;
import java.util.Map;

/** Java MCP tools 与 Python client 使用同名同参契约。 */
@Component
@ConditionalOnProperty(name = "practice.mcp.enabled", havingValue = "true", matchIfMissing = false)
public class JavaMcpTools {

    private final JavaMcpToolService tools;

    public JavaMcpTools(JavaMcpToolService tools) {
        this.tools = tools;
    }

    @McpTool(name = "search_question_bank", description = "Search question bank; max 5 items")
    public Map<String, Object> searchQuestionBank(
            @McpToolParam(description = "Owner id", required = true) String ownerId,
            @McpToolParam(description = "Search query", required = true) String query,
            @McpToolParam(description = "Max results", required = false) Integer limit) {
        require(ownerId, "ownerId");
        return tools.searchQuestionBank(ownerId, query, limit == null ? 5 : limit);
    }

    @McpTool(name = "run_code_judge", description = "Run sandbox judge; only side-effecting tool")
    public Map<String, Object> runCodeJudge(
            @McpToolParam(description = "Owner id", required = true) String ownerId,
            @McpToolParam(description = "Coding session id", required = true) String sessionId,
            @McpToolParam(description = "Question id", required = true) String questionId,
            @McpToolParam(description = "Language", required = true) String language,
            @McpToolParam(description = "Source", required = true) String source,
            @McpToolParam(description = "Visible only", required = false) Boolean visibleOnly) {
        require(ownerId, "ownerId");
        require(sessionId, "sessionId");
        require(questionId, "questionId");
        var result = tools.runCodeJudge(ownerId, sessionId, questionId, language, source,
                Boolean.TRUE.equals(visibleOnly));
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("status", result.status());
        payload.put("passedCases", result.passedCases());
        payload.put("totalCases", result.totalCases());
        payload.put("runtimeMs", result.runtimeMs());
        payload.put("stdout", JavaMcpToolService.truncate(result.stdout(), 600));
        payload.put("stderr", JavaMcpToolService.truncate(result.stderr(), 600));
        payload.put("compileOutput", JavaMcpToolService.truncate(result.compileOutput(), 1200));
        return tools.capPayload(payload);
    }

    @McpTool(name = "search_resume_chunks", description = "Search owner resume chunks; max 3")
    public Map<String, Object> searchResumeChunks(
            @McpToolParam(description = "Owner id", required = true) String ownerId,
            @McpToolParam(description = "Resume name", required = true) String resumeName,
            @McpToolParam(description = "Query", required = true) String query,
            @McpToolParam(description = "Max results", required = false) Integer limit) {
        require(ownerId, "ownerId");
        return tools.searchResumeChunks(ownerId, resumeName, query, limit == null ? 3 : limit);
    }

    private static void require(String value, String name) {
        if (!StringUtils.hasText(value)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, name + " is required");
        }
    }
}
