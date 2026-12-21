package com.zhongyue.interview.practice.plan;

import com.zhongyue.interview.practice.dto.PracticeQuestion;

import java.util.List;

public interface QuestionPlanProvider {

    List<PracticeQuestion> plan(QuestionPlanRequest request);

    String provider();

    String model();

    String promptVersion();
}
