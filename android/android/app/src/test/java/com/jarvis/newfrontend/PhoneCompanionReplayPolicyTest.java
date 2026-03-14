package com.jarvis.newfrontend;

import org.junit.Test;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

public class PhoneCompanionReplayPolicyTest {
    @Test
    public void replaysFreshIncomingCalls() {
        long now = 1_000_000L;
        assertTrue(PhoneCompanionReplayPolicy.shouldReplay("ringing", now - 5_000L, now));
        assertTrue(PhoneCompanionReplayPolicy.shouldReplay("offhook", now - 60_000L, now));
    }

    @Test
    public void rejectsEndedOrIdleStates() {
        long now = 1_000_000L;
        assertFalse(PhoneCompanionReplayPolicy.shouldReplay("ended", now - 1_000L, now));
        assertFalse(PhoneCompanionReplayPolicy.shouldReplay("idle", now - 1_000L, now));
    }

    @Test
    public void rejectsAncientEvents() {
        long now = 10_000_000L;
        long stale = now - PhoneCompanionReplayPolicy.MAX_REPLAYABLE_EVENT_AGE_MS - 1L;
        assertFalse(PhoneCompanionReplayPolicy.shouldReplay("offhook", stale, now));
    }

    @Test
    public void rejectsBrokenTimestamps() {
        long now = 1_000_000L;
        assertFalse(PhoneCompanionReplayPolicy.shouldReplay("ringing", 0L, now));
        assertFalse(PhoneCompanionReplayPolicy.shouldReplay("ringing", now + 1_000L, now));
    }
}
