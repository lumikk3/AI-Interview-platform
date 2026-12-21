package com.zhongyue.interview.analysis;

public record EvaluationRequest(
        String role,
        String jobDescription,
        String questionId,
        String questionText,
        String transcript,
        Integer durationSeconds,
        String ownerId,
        String sessionId,
        String answerId) {

    public EvaluationRequest(String role, String jobDescription, String questionId,
                             String questionText, String transcript, Integer durationSeconds) {
        this(role, jobDescription, questionId, questionText, transcript, durationSeconds, null, null, null);
    }

    public EvaluationRequest(String role, String jobDescription, String questionId,
                             String questionText, String transcript, Integer durationSeconds,
                             String sessionId, String answerId) {
        this(role, jobDescription, questionId, questionText, transcript, durationSeconds, null, sessionId, answerId);
    }
}
