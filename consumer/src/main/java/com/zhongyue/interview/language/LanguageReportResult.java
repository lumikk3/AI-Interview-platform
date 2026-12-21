package com.zhongyue.interview.language;

import java.util.List;

public record LanguageReportResult(
        Integer fluency,
        Integer vocabulary,
        Integer grammar,
        Integer task,
        String summary,
        List<String> improvements) {
}
