package com.zhongyue.interview.notification;

public record NotificationPreferencesView(
        boolean emailEnabled,
        boolean dailyReminder,
        boolean weeklyReport,
        boolean interviewCountdown,
        String reminderTime,
        String timezone) {
}
