package com.jarvis.newfrontend;

import org.junit.Test;

import static org.junit.Assert.assertEquals;

public class WhatsAppNotificationClassifierTest {
    @Test
    public void ignoresPlainTextMessagesEvenWithCallWords() {
        assertEquals(
            "",
            WhatsAppNotificationClassifier.classifyState(
                "",
                "Call me when you are free. Video call later?",
                "android.app.Notification$MessagingStyle",
                false,
                false,
                false,
                true,
                true,
                false
            )
        );
    }

    @Test
    public void detectsIncomingCallFromActions() {
        assertEquals(
            "ringing",
            WhatsAppNotificationClassifier.classifyState(
                "",
                "Incoming WhatsApp voice call",
                "",
                false,
                true,
                false,
                false,
                false,
                false
            )
        );
    }

    @Test
    public void detectsActiveCallFromCallCategoryAndOngoing() {
        assertEquals(
            "offhook",
            WhatsAppNotificationClassifier.classifyState(
                "call",
                "Return to call",
                "",
                true,
                false,
                false,
                false,
                false,
                false
            )
        );
    }

    @Test
    public void detectsEndedCallOnlyWithCallCategory() {
        assertEquals(
            "",
            WhatsAppNotificationClassifier.classifyState(
                "",
                "Missed voice call",
                "",
                false,
                false,
                false,
                false,
                false,
                false
            )
        );
        assertEquals(
            "ended",
            WhatsAppNotificationClassifier.classifyState(
                "call",
                "Missed voice call",
                "",
                false,
                false,
                false,
                false,
                false,
                false
            )
        );
    }

    @Test
    public void ignoresMessagingStyleNotificationsWithoutStrongCallSignals() {
        assertEquals(
            "",
            WhatsAppNotificationClassifier.classifyState(
                "msg",
                "Sarthak: hey call me after class",
                "android.app.Notification$MessagingStyle",
                true,
                false,
                false,
                true,
                true,
                false
            )
        );
    }

    @Test
    public void ignoresMessageNotificationsWithGenericActiveActionsOnly() {
        assertEquals(
            "",
            WhatsAppNotificationClassifier.classifyState(
                "msg",
                "24*7 badmoshi 24 new messages",
                "android.app.Notification$InboxStyle",
                false,
                false,
                true,
                true,
                true,
                false
            )
        );
    }

    @Test
    public void ignoresInboxStyleThreadsEvenIfTextMentionsCalls() {
        assertEquals(
            "",
            WhatsAppNotificationClassifier.classifyState(
                "",
                "24*7 badmoshi 27 messages video call later",
                "android.app.Notification$InboxStyle",
                true,
                false,
                true,
                true,
                true,
                false
            )
        );
    }

    @Test
    public void allowsFullScreenCallSignalWithoutReplyActions() {
        assertEquals(
            "ringing",
            WhatsAppNotificationClassifier.classifyState(
                "",
                "Incoming voice call",
                "",
                false,
                false,
                false,
                false,
                false,
                true
            )
        );
    }
}
