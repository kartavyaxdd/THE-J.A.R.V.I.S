package com.jarvis.newfrontend;

import android.app.Notification;
import android.os.Bundle;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;
import android.text.TextUtils;
import android.util.Log;

import com.getcapacitor.JSObject;

import java.util.Arrays;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

public class WhatsAppNotificationListenerService extends NotificationListenerService {
    private static final String TAG = "WhatsAppNotificationListener";
    private static final Set<String> WHATSAPP_PACKAGES = new HashSet<>(Arrays.asList("com.whatsapp", "com.whatsapp.w4b"));

    @Override
    public void onNotificationPosted(StatusBarNotification sbn) {
        if (sbn == null || !WHATSAPP_PACKAGES.contains(sbn.getPackageName())) {
            return;
        }
        if (!PhoneCompanionStateStore.isMonitoringEnabled(this)) {
            return;
        }

        Notification notification = sbn.getNotification();
        if (notification == null) {
            return;
        }

        String provider = "whatsapp";
        String state = classifyState(notification, sbn.getKey());
        if (TextUtils.isEmpty(state)) {
            return;
        }
        Log.i(
            TAG,
            "Accepted WhatsApp call notification"
                + " key=" + safeValue(sbn.getKey())
                + " state=" + state
                + " caller=" + safeValue(extractCallerLabel(notification))
        );

        String callerLabel = extractCallerLabel(notification);
        JSObject event = PhoneCompanionStateStore.updateVoipEvent(this, provider, state, callerLabel, sbn.getKey());
        if (event == null) {
            return;
        }

        if ("ended".equals(state)) {
            PhoneCompanionPlugin.stopForegroundCompanionService(this);
        } else {
            String status = "ringing".equals(state)
                ? "Incoming WhatsApp call detected. Open Jarvis companion."
                : "WhatsApp call active. Open Jarvis companion.";
            PhoneCompanionPlugin.startForegroundCompanionService(this, "JARVIS WhatsApp Companion", status, "Dismiss");
        }

        PhoneCompanionPlugin.dispatchNativeEvent(event);
    }

    @Override
    public void onNotificationRemoved(StatusBarNotification sbn) {
        if (sbn == null || !WHATSAPP_PACKAGES.contains(sbn.getPackageName())) {
            return;
        }
        if (!PhoneCompanionStateStore.isMonitoringEnabled(this)) {
            return;
        }
        if (!PhoneCompanionStateStore.shouldEndVoipCall(this, "whatsapp", sbn.getKey())) {
            return;
        }

        JSObject event = PhoneCompanionStateStore.updateVoipEvent(this, "whatsapp", "ended", "", sbn.getKey());
        if (event == null) {
            return;
        }
        PhoneCompanionPlugin.stopForegroundCompanionService(this);
        PhoneCompanionPlugin.dispatchNativeEvent(event);
    }

    private String classifyState(Notification notification, String notificationKey) {
        Bundle extras = notification.extras;
        String category = notification.category == null ? "" : notification.category.toLowerCase(Locale.ROOT);
        String text = extractNotificationText(notification).toLowerCase(Locale.ROOT);
        String template = extractTemplateName(extras);
        boolean hasIncomingActions = hasAction(notification, "answer", "decline");
        boolean hasActiveCallActions = hasAction(notification, "hang up", "speaker", "end");
        boolean hasReplyActions = hasAction(notification, "reply", "mark as read");
        boolean isOngoing = (notification.flags & Notification.FLAG_ONGOING_EVENT) != 0;
        boolean hasMessagesPayload = extras != null && extras.containsKey(Notification.EXTRA_MESSAGES);
        boolean hasFullScreenIntent = notification.fullScreenIntent != null;
        String state = WhatsAppNotificationClassifier.classifyState(
            category,
            text,
            template,
            isOngoing,
            hasIncomingActions,
            hasActiveCallActions,
            hasReplyActions,
            hasMessagesPayload,
            hasFullScreenIntent
        );
        if (!TextUtils.isEmpty(state)) {
            return state;
        }
        logIgnoredNotification(
            notificationKey,
            category,
            text,
            template,
            isOngoing,
            hasIncomingActions,
            hasActiveCallActions,
            hasReplyActions
        );
        return "";
    }

    private String extractCallerLabel(Notification notification) {
        Bundle extras = notification.extras;
        if (extras == null) {
            return "WhatsApp caller";
        }
        CharSequence title = extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE);
        if (TextUtils.isEmpty(title)) {
            title = extras.getCharSequence(Notification.EXTRA_TITLE);
        }
        if (!TextUtils.isEmpty(title)) {
            return title.toString().trim();
        }
        return "WhatsApp caller";
    }

    private String extractNotificationText(Notification notification) {
        Bundle extras = notification.extras;
        if (extras == null) {
            return "";
        }
        StringBuilder builder = new StringBuilder();
        append(builder, extras.getCharSequence(Notification.EXTRA_TITLE));
        append(builder, extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE));
        append(builder, extras.getCharSequence(Notification.EXTRA_TEXT));
        append(builder, extras.getCharSequence(Notification.EXTRA_SUB_TEXT));
        return builder.toString().trim();
    }

    private boolean hasAction(Notification notification, String... fragments) {
        if (notification.actions == null) {
            return false;
        }
        for (Notification.Action action : notification.actions) {
            CharSequence title = action.title;
            String normalized = title == null ? "" : title.toString().toLowerCase(Locale.ROOT);
            for (String fragment : fragments) {
                if (normalized.contains(fragment)) {
                    return true;
                }
            }
        }
        return false;
    }

    private String extractTemplateName(Bundle extras) {
        if (extras == null) {
            return "";
        }
        String template = extras.getString(Notification.EXTRA_TEMPLATE, "");
        return template == null ? "" : template.toLowerCase(Locale.ROOT);
    }

    private void logIgnoredNotification(
        String notificationKey,
        String category,
        String text,
        String template,
        boolean isOngoing,
        boolean hasIncomingActions,
        boolean hasActiveCallActions,
        boolean hasReplyActions
    ) {
        Log.d(
            TAG,
            "Ignoring WhatsApp notification without structural call signals"
                + " key=" + safeValue(notificationKey)
                + " category=" + safeValue(category)
                + " template=" + safeValue(template)
                + " ongoing=" + isOngoing
                + " incomingActions=" + hasIncomingActions
                + " activeCallActions=" + hasActiveCallActions
                + " replyActions=" + hasReplyActions
                + " text=" + safeValue(trimForLog(text))
        );
    }

    private String trimForLog(String value) {
        if (TextUtils.isEmpty(value)) {
            return "";
        }
        String normalized = value.replace('\n', ' ').trim();
        if (normalized.length() <= 120) {
            return normalized;
        }
        return normalized.substring(0, 120) + "...";
    }

    private String safeValue(String value) {
        return TextUtils.isEmpty(value) ? "<empty>" : value;
    }

    private void append(StringBuilder builder, CharSequence value) {
        if (TextUtils.isEmpty(value)) {
            return;
        }
        if (builder.length() > 0) {
            builder.append(' ');
        }
        builder.append(value);
    }
}
