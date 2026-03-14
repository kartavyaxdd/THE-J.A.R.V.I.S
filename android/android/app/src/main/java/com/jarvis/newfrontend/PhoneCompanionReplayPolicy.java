package com.jarvis.newfrontend;

final class PhoneCompanionReplayPolicy {
    static final long MAX_REPLAYABLE_EVENT_AGE_MS = 4L * 60L * 60L * 1000L;

    private PhoneCompanionReplayPolicy() {}

    static boolean shouldReplay(String state, long timestampMs, long nowMs) {
        if (state == null) {
            return false;
        }
        String normalized = state.trim().toLowerCase();
        if (!"ringing".equals(normalized) && !"offhook".equals(normalized)) {
            return false;
        }
        if (timestampMs <= 0L || nowMs <= 0L || nowMs < timestampMs) {
            return false;
        }
        return (nowMs - timestampMs) <= MAX_REPLAYABLE_EVENT_AGE_MS;
    }
}
