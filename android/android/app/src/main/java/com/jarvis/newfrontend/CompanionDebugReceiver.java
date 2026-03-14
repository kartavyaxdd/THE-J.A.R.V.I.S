package com.jarvis.newfrontend;

import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.text.TextUtils;
import android.util.Log;

import com.getcapacitor.JSObject;

public class CompanionDebugReceiver extends BroadcastReceiver {
    public static final String ACTION_SIMULATE = "com.jarvis.newfrontend.DEBUG_COMPANION_EVENT";
    public static final String ACTION_CLASSIFY_WHATSAPP = "com.jarvis.newfrontend.DEBUG_CLASSIFY_WHATSAPP";
    private static final String TAG = "CompanionDebugReceiver";
    private static final String PREFS_NAME = "jarvis_phone_companion";
    private static final String KEY_DEBUG_CLASSIFIER_RESULT = "debug_classifier_result";
    private static final String KEY_DEBUG_CLASSIFIER_DETAILS = "debug_classifier_details";

    @Override
    public void onReceive(Context context, Intent intent) {
        boolean isDebuggable = (context.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
        if (!isDebuggable || intent == null) {
            return;
        }
        String action = intent.getAction();
        if (ACTION_CLASSIFY_WHATSAPP.equals(action)) {
            handleClassifierDebug(context, intent);
            return;
        }
        if (!ACTION_SIMULATE.equals(action)) {
            return;
        }

        boolean enableMonitoring = intent.getBooleanExtra("enableMonitoring", true);
        if (enableMonitoring) {
            PhoneCompanionStateStore.setMonitoringEnabled(context, true);
        }

        String provider = normalize(intent.getStringExtra("provider"), "whatsapp");
        String state = normalize(intent.getStringExtra("state"), "ringing");
        String callerNumber = normalize(intent.getStringExtra("callerNumber"), "");
        String callerLabel = normalize(
            intent.getStringExtra("callerLabel"),
            "whatsapp".equals(provider) ? "WhatsApp caller" : "Unknown caller"
        );
        String notificationKey = normalize(intent.getStringExtra("notificationKey"), "debug_" + provider);

        JSObject event = PhoneCompanionStateStore.updateCompanionEvent(
            context,
            provider,
            state,
            callerNumber,
            callerLabel,
            notificationKey
        );
        if (event == null) {
            return;
        }

        if ("ended".equals(state)) {
            PhoneCompanionPlugin.stopForegroundCompanionService(context);
        } else {
            String title = "whatsapp".equals(provider) ? "JARVIS WhatsApp Companion" : "JARVIS Companion";
            String status = "ringing".equals(state)
                ? ("whatsapp".equals(provider)
                    ? "Incoming WhatsApp call detected. Open Jarvis companion."
                    : "Incoming phone call detected. Open Jarvis companion.")
                : ("whatsapp".equals(provider)
                    ? "WhatsApp call active. Open Jarvis companion."
                    : "Real phone call active. Open Jarvis companion.");
            PhoneCompanionPlugin.startForegroundCompanionService(context, title, status, "Dismiss");
        }

        if (intent.getBooleanExtra("openApp", false)) {
            Intent launchIntent = new Intent(context, MainActivity.class);
            launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            context.startActivity(launchIntent);
        }

        PhoneCompanionPlugin.dispatchNativeEvent(event);
    }

    private void handleClassifierDebug(Context context, Intent intent) {
        String category = normalize(intent.getStringExtra("category"), "");
        String text = normalize(intent.getStringExtra("text"), "");
        String template = normalize(intent.getStringExtra("template"), "");
        boolean isOngoing = intent.getBooleanExtra("isOngoing", false);
        boolean hasIncomingActions = intent.getBooleanExtra("hasIncomingActions", false);
        boolean hasActiveCallActions = intent.getBooleanExtra("hasActiveCallActions", false);
        boolean hasReplyActions = intent.getBooleanExtra("hasReplyActions", false);
        boolean hasMessagesPayload = intent.getBooleanExtra("hasMessagesPayload", false);
        boolean hasFullScreenIntent = intent.getBooleanExtra("hasFullScreenIntent", false);

        String result = WhatsAppNotificationClassifier.classifyState(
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
        String details = "category=" + category
            + "; text=" + text
            + "; template=" + template
            + "; ongoing=" + isOngoing
            + "; incomingActions=" + hasIncomingActions
            + "; activeCallActions=" + hasActiveCallActions
            + "; replyActions=" + hasReplyActions
            + "; messagesPayload=" + hasMessagesPayload
            + "; fullScreenIntent=" + hasFullScreenIntent
            + "; result=" + result;
        SharedPreferences prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        prefs.edit()
            .putString(KEY_DEBUG_CLASSIFIER_RESULT, TextUtils.isEmpty(result) ? "<ignored>" : result)
            .putString(KEY_DEBUG_CLASSIFIER_DETAILS, details)
            .apply();
        Log.i(TAG, "WhatsApp classifier debug: " + details);
    }

    private String normalize(String value, String fallback) {
        if (TextUtils.isEmpty(value)) {
            return fallback;
        }
        return value.trim();
    }
}
