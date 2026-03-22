package com.jarvis.newfrontend;

import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

public class AssistantLaunchReadinessTest {
    @Test
    public void returnsEverywhereReadyWhenAllCapabilitiesPresent() {
        AssistantLaunchReadiness.Result payload = AssistantLaunchReadiness.build(
            true,
            true,
            true,
            true,
            true,
            true,
            false
        );

        assertTrue(payload.quickStartAvailable);
        assertTrue(payload.everywhereReady);
        assertEquals("show_overlay", payload.preferredEntryAction);
        assertEquals("everywhere_ready", payload.experienceLevel);
        assertEquals("Overlay summon", payload.entrySurfaceLabel);
        assertEquals("Ready from anywhere on your phone", payload.summary);
        assertEquals(0, payload.blockers.size());
    }

    @Test
    public void prefersSettingsWhenVoiceCannotStart() {
        AssistantLaunchReadiness.Result payload = AssistantLaunchReadiness.build(
            false,
            false,
            true,
            false,
            false,
            false,
            false
        );

        assertFalse(payload.quickStartAvailable);
        assertEquals("open_settings", payload.preferredEntryAction);
        assertEquals("setup_required", payload.experienceLevel);
        assertEquals("Complete setup", payload.entrySurfaceLabel);
        assertTrue(payload.hardBlockers.contains("backend"));
        assertTrue(payload.hardBlockers.contains("microphone"));
    }

    @Test
    public void prefersVoiceWhenQuickStartIsPossibleButOverlayIsBlocked() {
        AssistantLaunchReadiness.Result payload = AssistantLaunchReadiness.build(
            true,
            true,
            true,
            false,
            true,
            true,
            false
        );

        assertTrue(payload.quickStartAvailable);
        assertFalse(payload.everywhereReady);
        assertEquals("start_voice", payload.preferredEntryAction);
        assertEquals("voice_ready", payload.experienceLevel);
        assertEquals("Talk ready, overlay blocked", payload.summary);
    }

    @Test
    public void keepsLaunchReadinessFocusedOnSummonEvenWithPendingConfirmation() {
        AssistantLaunchReadiness.Result payload = AssistantLaunchReadiness.build(
            true,
            true,
            true,
            true,
            true,
            true,
            true
        );

        assertEquals("show_overlay", payload.preferredEntryAction);
        assertEquals("Overlay summon", payload.entrySurfaceLabel);
        assertEquals("Ready from anywhere on your phone", payload.summary);
    }
}
