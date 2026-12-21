package com.zhongyue.interview.goal;

import java.util.UUID;

public record PlanItemView(
        UUID id,
        String kind,
        String title,
        int estimatedMinutes,
        String status,
        UUID sessionId,
        int position) {
}
