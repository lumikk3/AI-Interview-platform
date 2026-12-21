package com.zhongyue.interview.profile;

import java.time.Instant;

public record ProfileView(
        String loginName,
        String displayName,
        String email,
        String timezone,
        String fontScale,
        boolean reduceMotion,
        String theme,
        String language,
        Instant joinedAt) {
}
