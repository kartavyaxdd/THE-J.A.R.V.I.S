package com.jarvis.newfrontend;

final class WhatsAppNotificationClassifier {
    private WhatsAppNotificationClassifier() {}

    static String classifyState(
        String category,
        String text,
        String template,
        boolean isOngoing,
        boolean hasIncomingActions,
        boolean hasActiveCallActions,
        boolean hasReplyActions,
        boolean hasMessagesPayload,
        boolean hasFullScreenIntent
    ) {
        String normalizedCategory = category == null ? "" : category.trim().toLowerCase();
        String normalizedText = text == null ? "" : text.trim().toLowerCase();
        String normalizedTemplate = template == null ? "" : template.trim().toLowerCase();
        boolean hasCallCategory = "call".equals(normalizedCategory);
        boolean hasMessageCategory = "msg".equals(normalizedCategory) || "message".equals(normalizedCategory);
        boolean hasCallKeywords = normalizedText.contains("voice call")
            || normalizedText.contains("video call")
            || normalizedText.contains("incoming call")
            || normalizedText.contains("missed call")
            || normalizedText.contains("call in progress")
            || normalizedText.contains("return to call");
        boolean hasEndedKeywords = normalizedText.contains("missed")
            || normalizedText.contains("ended")
            || normalizedText.contains("declined");
        boolean looksLikeMessageNotification = hasMessageCategory
            || hasReplyActions
            || hasMessagesPayload
            || normalizedTemplate.contains("messagingstyle")
            || normalizedTemplate.contains("inboxstyle");
        boolean hasVerifiedActiveCallSignals = hasActiveCallActions && (hasCallCategory || hasCallKeywords || hasFullScreenIntent);
        boolean hasStrongCallSignals = hasIncomingActions
            || hasVerifiedActiveCallSignals
            || hasCallCategory
            || hasFullScreenIntent;

        if (looksLikeMessageNotification && !hasIncomingActions && !hasCallCategory && !hasFullScreenIntent) {
            return "";
        }

        if (hasEndedKeywords && hasStrongCallSignals) {
            return "ended";
        }

        if (
            hasIncomingActions
            || (hasCallCategory && (normalizedText.contains("incoming") || normalizedText.contains("voice call") || normalizedText.contains("video call")))
            || (hasFullScreenIntent && !isOngoing && hasCallKeywords)
        ) {
            return "ringing";
        }

        if (
            hasVerifiedActiveCallSignals
            || (hasCallCategory && isOngoing)
            || (hasFullScreenIntent && isOngoing)
            || (hasCallCategory && normalizedText.contains("return to call"))
        ) {
            return "offhook";
        }
        return "";
    }
}
