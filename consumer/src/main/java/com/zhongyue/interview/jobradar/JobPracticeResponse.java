package com.zhongyue.interview.jobradar;

import com.zhongyue.interview.practice.dto.PracticeQuestion;

import java.util.List;
import java.util.UUID;

public record JobPracticeResponse(UUID sessionId, List<PracticeQuestion> questions, List<String> focus) { }
