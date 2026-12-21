package com.zhongyue.interview.practice.dto;

import java.time.Instant;

public record MediaSignedUrlView(String url, Instant expiresAt, long ttlSeconds) { }
