package com.zhongyue.interview.avatar;

/** Provider-agnostic text-to-speech contract. */
public interface TtsProvider {

    SpeechAudio synthesize(String text);
}
