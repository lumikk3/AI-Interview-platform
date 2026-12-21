package com.zhongyue.interview.resume;

import com.zhongyue.interview.resume.dto.ResumeOptimizationResult;

/** 简历优化供应商（真实实现走大模型，测试可替换）。 */
public interface ResumeOptimizationProvider {

    ResumeOptimizationResult optimize(
            String role,
            String jobDescription,
            String resumeText,
            String language,
            String documentType);

    /** 用于落库记录是哪个模型给的结果。 */
    String modelName();
}
