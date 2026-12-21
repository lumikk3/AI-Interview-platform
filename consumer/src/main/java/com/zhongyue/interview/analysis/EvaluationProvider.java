package com.zhongyue.interview.analysis;

public interface EvaluationProvider {

    EvaluationOutcome evaluate(EvaluationRequest request);

    EvaluationProvenance provenance();
}
