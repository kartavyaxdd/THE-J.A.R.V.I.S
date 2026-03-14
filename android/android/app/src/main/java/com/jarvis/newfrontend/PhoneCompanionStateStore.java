package com.jarvis.newfrontend;

import android.Manifest;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import android.provider.ContactsContract;
import android.provider.Settings;
import android.text.TextUtils;
import android.net.Uri;
import android.content.pm.PackageManager;
import androidx.core.app.NotificationManagerCompat;
import androidx.core.content.ContextCompat;

import com.getcapacitor.JSObject;

import java.util.UUID;

public final class PhoneCompanionStateStore {
    private static final String PREFS_NAME = "jarvis_phone_companion";
    private static final String KEY_MONITORING_ENABLED = "monitoring_enabled";
    private static final String KEY_PENDING_EVENT = "pending_event";
    private static final String KEY_LATEST_EVENT = "latest_event";
    private static final String KEY_CURRENT_CALL_ID = "current_call_id";
    private static final String KEY_CURRENT_STATE = "current_state";
    private static final String KEY_CURRENT_PROVIDER = "current_provider";
    private static final String KEY_CURRENT_DIRECTION = "current_direction";
    private static final String KEY_CURRENT_NUMBER = "current_number";
    private static final String KEY_CURRENT_LABEL = "current_label";
    private static final String KEY_CURRENT_NOTIFICATION_KEY = "current_notification_key";
    private static final String KEY_LAST_EVENT_SIGNATURE = "last_event_signature";
    private static final String KEY_LAST_EVENT_TS = "last_event_ts";
    private static final long DUPLICATE_EVENT_WINDOW_MS = 2500L;
    private static final long STALE_EVENT_WINDOW_MS = 120000L;

    private PhoneCompanionStateStore() {}

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }

    public static void setMonitoringEnabled(Context context, boolean enabled) {
        prefs(context).edit().putBoolean(KEY_MONITORING_ENABLED, enabled).apply();
    }

    public static boolean isMonitoringEnabled(Context context) {
        return prefs(context).getBoolean(KEY_MONITORING_ENABLED, false);
    }

    public static JSObject buildCapabilities(Context context) {
        JSObject payload = new JSObject();
        boolean hasPhoneState = hasPermission(context, Manifest.permission.READ_PHONE_STATE);
        boolean hasContacts = hasPermission(context, Manifest.permission.READ_CONTACTS);
        boolean hasNotifications = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU
            || hasPermission(context, Manifest.permission.POST_NOTIFICATIONS);
        boolean hasNotificationAccess = hasNotificationListenerAccess(context);

        payload.put("canDetectCalls", hasPhoneState);
        payload.put("canDetectVoipCalls", hasNotificationAccess);
        payload.put("canShowOverlay", Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(context));
        payload.put("canCaptureMicDuringCall", false);
        payload.put("canCaptureCallAudio", false);
        payload.put("requiresDefaultDialer", true);
        payload.put("supportsFullTranscription", false);
        payload.put("hasPhoneStatePermission", hasPhoneState);
        payload.put("hasContactsPermission", hasContacts);
        payload.put("hasNotificationPermission", hasNotifications);
        payload.put("hasNotificationListenerAccess", hasNotificationAccess);
        payload.put("monitoringEnabled", isMonitoringEnabled(context));
        return payload;
    }

    public static JSObject updateCallEvent(Context context, String nativeState, String callerNumber) {
        return updateCompanionEvent(context, "cellular", nativeState, callerNumber, "", "");
    }

    public static JSObject updateVoipEvent(
        Context context,
        String provider,
        String nativeState,
        String callerLabel,
        String notificationKey
    ) {
        return updateCompanionEvent(context, provider, nativeState, "", callerLabel, notificationKey);
    }

    public static boolean shouldEndVoipCall(Context context, String provider, String notificationKey) {
        SharedPreferences prefs = prefs(context);
        String activeProvider = prefs.getString(KEY_CURRENT_PROVIDER, "cellular");
        String activeNotificationKey = prefs.getString(KEY_CURRENT_NOTIFICATION_KEY, "");
        String currentState = prefs.getString(KEY_CURRENT_STATE, "idle");
        return provider != null
            && provider.equals(activeProvider)
            && !TextUtils.isEmpty(notificationKey)
            && notificationKey.equals(activeNotificationKey)
            && !"idle".equals(currentState);
    }

    public static JSObject updateCompanionEvent(
        Context context,
        String provider,
        String nativeState,
        String callerNumber,
        String callerLabelHint,
        String notificationKey
    ) {
        SharedPreferences prefs = prefs(context);
        String previousState = prefs.getString(KEY_CURRENT_STATE, "idle");
        String previousCallId = prefs.getString(KEY_CURRENT_CALL_ID, "");
        String previousProvider = prefs.getString(KEY_CURRENT_PROVIDER, "cellular");
        String previousDirection = prefs.getString(KEY_CURRENT_DIRECTION, "unknown");
        String previousNumber = prefs.getString(KEY_CURRENT_NUMBER, "");
        String previousLabel = prefs.getString(KEY_CURRENT_LABEL, "Unknown caller");
        String previousNotificationKey = prefs.getString(KEY_CURRENT_NOTIFICATION_KEY, "");
        String previousSignature = prefs.getString(KEY_LAST_EVENT_SIGNATURE, "");
        long previousEventTs = prefs.getLong(KEY_LAST_EVENT_TS, 0L);
        long now = System.currentTimeMillis();

        String normalizedNumber = !TextUtils.isEmpty(callerNumber) ? callerNumber.trim() : previousNumber;
        String normalizedProvider = TextUtils.isEmpty(provider) ? "cellular" : provider.trim().toLowerCase();
        String callerLabel;
        if (!TextUtils.isEmpty(callerLabelHint)) {
            callerLabel = callerLabelHint.trim();
        } else if (!TextUtils.isEmpty(normalizedNumber)) {
            callerLabel = resolveCallerLabel(context, normalizedNumber);
        } else {
            callerLabel = previousLabel;
        }

        if ("idle".equals(nativeState) && TextUtils.isEmpty(previousCallId) && "idle".equals(previousState)) {
            return null;
        }

        String direction;
        String callId;
        boolean reuseCurrentCall = shouldReuseCurrentCall(
            normalizedProvider,
            previousProvider,
            previousCallId,
            normalizedNumber,
            previousNumber,
            callerLabel,
            previousLabel,
            notificationKey,
            previousNotificationKey
        );
        if ("ringing".equals(nativeState)) {
            direction = "incoming";
            callId = reuseCurrentCall
                ? previousCallId
                : buildCallId(normalizedProvider, callerLabel, notificationKey);
        } else if ("offhook".equals(nativeState)) {
            direction = "ringing".equals(previousState) || "incoming".equals(previousDirection) ? "incoming" : "outgoing";
            callId = reuseCurrentCall
                ? previousCallId
                : buildCallId(normalizedProvider, callerLabel, notificationKey);
        } else {
            direction = !TextUtils.isEmpty(previousDirection) ? previousDirection : "unknown";
            callId = !TextUtils.isEmpty(previousCallId)
                ? previousCallId
                : buildCallId(
                    !TextUtils.isEmpty(previousProvider) ? previousProvider : normalizedProvider,
                    !TextUtils.isEmpty(previousLabel) ? previousLabel : callerLabel,
                    !TextUtils.isEmpty(previousNotificationKey) ? previousNotificationKey : notificationKey
                );
            nativeState = "ended";
        }

        String eventSignature = String.join(
            "|",
            normalizedProvider,
            nativeState,
            direction,
            TextUtils.isEmpty(notificationKey) ? "" : notificationKey,
            TextUtils.isEmpty(normalizedNumber) ? "" : normalizedNumber,
            TextUtils.isEmpty(callerLabel) ? "" : callerLabel
        );
        if (eventSignature.equals(previousSignature) && (now - previousEventTs) < DUPLICATE_EVENT_WINDOW_MS) {
            return null;
        }

        JSObject event = new JSObject();
        event.put("callId", callId);
        event.put("provider", normalizedProvider);
        event.put("state", nativeState);
        event.put("direction", direction);
        event.put("callerNumber", normalizedNumber == null ? "" : normalizedNumber);
        event.put("callerLabel", callerLabel == null ? "Unknown caller" : callerLabel);
        event.put("timestamp", now);

        SharedPreferences.Editor editor = prefs.edit();
        editor.putString(KEY_LATEST_EVENT, event.toString());
        editor.putString(KEY_PENDING_EVENT, event.toString());
        editor.putString(KEY_LAST_EVENT_SIGNATURE, eventSignature);
        editor.putLong(KEY_LAST_EVENT_TS, now);
        if ("ended".equals(nativeState)) {
            editor.remove(KEY_CURRENT_CALL_ID);
            editor.putString(KEY_CURRENT_STATE, "idle");
            editor.putString(KEY_CURRENT_PROVIDER, normalizedProvider);
            editor.putString(KEY_CURRENT_DIRECTION, direction);
            editor.remove(KEY_CURRENT_NUMBER);
            editor.remove(KEY_CURRENT_LABEL);
            editor.remove(KEY_CURRENT_NOTIFICATION_KEY);
        } else {
            editor.putString(KEY_CURRENT_CALL_ID, callId);
            editor.putString(KEY_CURRENT_STATE, nativeState);
            editor.putString(KEY_CURRENT_PROVIDER, normalizedProvider);
            editor.putString(KEY_CURRENT_DIRECTION, direction);
            editor.putString(KEY_CURRENT_NUMBER, normalizedNumber == null ? "" : normalizedNumber);
            editor.putString(KEY_CURRENT_LABEL, callerLabel == null ? "Unknown caller" : callerLabel);
            editor.putString(KEY_CURRENT_NOTIFICATION_KEY, notificationKey == null ? "" : notificationKey);
        }
        editor.apply();
        return event;
    }

    public static JSObject getPendingEvent(Context context) {
        return readReplayableEvent(context, KEY_PENDING_EVENT);
    }

    public static JSObject getLatestEvent(Context context) {
        return readReplayableEvent(context, KEY_LATEST_EVENT);
    }

    public static JSObject getFreshPendingEvent(Context context) {
        return getFreshEvent(context, KEY_PENDING_EVENT);
    }

    public static JSObject getFreshLatestEvent(Context context) {
        return getFreshEvent(context, KEY_LATEST_EVENT);
    }

    public static void clearPendingEvent(Context context) {
        prefs(context).edit().remove(KEY_PENDING_EVENT).apply();
    }

    private static JSObject getFreshEvent(Context context, String key) {
        JSObject event = parseEventString(prefs(context).getString(key, ""));
        if (event == null) {
            return null;
        }
        String state = event.optString("state", "");
        long timestamp = event.optLong("timestamp", 0L);
        if (!isStaleEvent(state, timestamp)) {
            return event;
        }
        clearStaleActiveState(context);
        return null;
    }

    private static boolean isStaleEvent(String state, long timestamp) {
        if (TextUtils.isEmpty(state) || "ended".equals(state) || "idle".equals(state) || timestamp <= 0L) {
            return false;
        }
        return (System.currentTimeMillis() - timestamp) > STALE_EVENT_WINDOW_MS;
    }

    private static void clearStaleActiveState(Context context) {
        SharedPreferences.Editor editor = prefs(context).edit();
        editor.remove(KEY_PENDING_EVENT);
        editor.remove(KEY_LATEST_EVENT);
        editor.remove(KEY_CURRENT_CALL_ID);
        editor.putString(KEY_CURRENT_STATE, "idle");
        editor.putString(KEY_CURRENT_PROVIDER, "cellular");
        editor.putString(KEY_CURRENT_DIRECTION, "unknown");
        editor.remove(KEY_CURRENT_NUMBER);
        editor.remove(KEY_CURRENT_LABEL);
        editor.remove(KEY_CURRENT_NOTIFICATION_KEY);
        editor.apply();
    }

    private static JSObject parseEventString(String raw) {
        if (TextUtils.isEmpty(raw)) {
            return null;
        }
        try {
            org.json.JSONObject json = new org.json.JSONObject(raw);
            JSObject payload = new JSObject();
            payload.put("callId", json.optString("callId", ""));
            payload.put("provider", json.optString("provider", "cellular"));
            payload.put("state", json.optString("state", ""));
            payload.put("direction", json.optString("direction", "unknown"));
            payload.put("callerNumber", json.optString("callerNumber", ""));
            payload.put("callerLabel", json.optString("callerLabel", "Unknown caller"));
            payload.put("timestamp", json.optLong("timestamp", System.currentTimeMillis()));
            return payload;
        } catch (Exception ignored) {
            return null;
        }
    }

    private static JSObject readReplayableEvent(Context context, String key) {
        JSObject event = parseEventString(prefs(context).getString(key, ""));
        if (event == null) {
            return null;
        }
        String state = event.optString("state", "");
        long timestamp = event.optLong("timestamp", 0L);
        long now = System.currentTimeMillis();
        if (PhoneCompanionReplayPolicy.shouldReplay(state, timestamp, now)) {
            return event;
        }
        if ("ringing".equals(state) || "offhook".equals(state)) {
            clearStaleCallState(context);
        }
        return null;
    }

    private static void clearStaleCallState(Context context) {
        prefs(context).edit()
            .remove(KEY_PENDING_EVENT)
            .remove(KEY_LATEST_EVENT)
            .remove(KEY_CURRENT_CALL_ID)
            .putString(KEY_CURRENT_STATE, "idle")
            .remove(KEY_CURRENT_PROVIDER)
            .remove(KEY_CURRENT_DIRECTION)
            .remove(KEY_CURRENT_NUMBER)
            .remove(KEY_CURRENT_LABEL)
            .remove(KEY_CURRENT_NOTIFICATION_KEY)
            .remove(KEY_LAST_EVENT_SIGNATURE)
            .remove(KEY_LAST_EVENT_TS)
            .apply();
    }

    private static boolean hasPermission(Context context, String permission) {
        return ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED;
    }

    private static boolean hasNotificationListenerAccess(Context context) {
        return NotificationManagerCompat.getEnabledListenerPackages(context).contains(context.getPackageName());
    }

    private static boolean shouldReuseCurrentCall(
        String provider,
        String previousProvider,
        String previousCallId,
        String callerNumber,
        String previousNumber,
        String callerLabel,
        String previousLabel,
        String notificationKey,
        String previousNotificationKey
    ) {
        if (TextUtils.isEmpty(previousCallId) || TextUtils.isEmpty(provider) || !provider.equals(previousProvider)) {
            return false;
        }
        if ("cellular".equals(provider)) {
            if (!TextUtils.isEmpty(callerNumber) && callerNumber.equals(previousNumber)) {
                return true;
            }
            return !TextUtils.isEmpty(callerLabel) && callerLabel.equals(previousLabel);
        }
        if (!TextUtils.isEmpty(notificationKey) && !TextUtils.isEmpty(previousNotificationKey)) {
            return notificationKey.equals(previousNotificationKey);
        }
        return !TextUtils.isEmpty(callerLabel) && callerLabel.equals(previousLabel);
    }

    private static String buildCallId(String provider, String callerLabel, String notificationKey) {
        String prefix = TextUtils.isEmpty(provider) ? "native" : provider.trim().toLowerCase();
        String labelSeed = !TextUtils.isEmpty(callerLabel)
            ? callerLabel.trim().replaceAll("[^A-Za-z0-9]+", "_").toLowerCase()
            : (!TextUtils.isEmpty(notificationKey) ? Integer.toHexString(notificationKey.hashCode()) : UUID.randomUUID().toString().replace("-", "").substring(0, 8));
        String entropy = UUID.randomUUID().toString().replace("-", "").substring(0, 6);
        return prefix + "_" + labelSeed + "_" + System.currentTimeMillis() + "_" + entropy;
    }

    private static String resolveCallerLabel(Context context, String phoneNumber) {
        if (TextUtils.isEmpty(phoneNumber) || !hasPermission(context, Manifest.permission.READ_CONTACTS)) {
            return "Unknown caller";
        }
        Uri uri = Uri.withAppendedPath(ContactsContract.PhoneLookup.CONTENT_FILTER_URI, Uri.encode(phoneNumber));
        try (android.database.Cursor cursor = context.getContentResolver().query(
            uri,
            new String[] { ContactsContract.PhoneLookup.DISPLAY_NAME },
            null,
            null,
            null
        )) {
            if (cursor != null && cursor.moveToFirst()) {
                int index = cursor.getColumnIndex(ContactsContract.PhoneLookup.DISPLAY_NAME);
                if (index >= 0) {
                    String name = cursor.getString(index);
                    if (!TextUtils.isEmpty(name)) {
                        return name;
                    }
                }
            }
        } catch (Exception ignored) {
            // Fall through to the generic label.
        }
        return "Unknown caller";
    }
}
