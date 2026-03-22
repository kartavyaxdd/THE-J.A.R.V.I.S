package com.jarvis.newfrontend;

import android.Manifest;
import android.app.role.RoleManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;
import android.text.TextUtils;

import androidx.core.app.NotificationManagerCompat;
import androidx.core.content.ContextCompat;

import com.getcapacitor.JSObject;

import org.json.JSONObject;

import java.time.Instant;

public final class AssistantStateStore {
    private static final String PREFS_NAME = "jarvis_assistant";
    private static final long PENDING_CONFIRMATION_TTL_MS = 15L * 60L * 1000L;
    private static final long PENDING_RESUME_ACTION_TTL_MS = 15L * 60L * 1000L;
    private static final String KEY_API_BASE_URL = "api_base_url";
    private static final String KEY_DEVICE_ID = "device_id";
    private static final String KEY_DEVICE_NAME = "device_name";
    private static final String KEY_SERVICE_ACTIVE = "service_active";
    private static final String KEY_CONNECTED = "connected";
    private static final String KEY_STATE = "state";
    private static final String KEY_STATUS = "status";
    private static final String KEY_SESSION_ID = "session_id";
    private static final String KEY_WAKE_WORD = "wake_word";
    private static final String KEY_PARTIAL_TRANSCRIPT = "partial_transcript";
    private static final String KEY_FINAL_TRANSCRIPT = "final_transcript";
    private static final String KEY_RESPONSE_TEXT = "response_text";
    private static final String KEY_LAST_ERROR = "last_error";
    private static final String KEY_MUTED = "muted";
    private static final String KEY_QUEUE_DEPTH = "queue_depth";
    private static final String KEY_LAST_PLAYBACK_STARTED_AT = "last_playback_started_at";
    private static final String KEY_LAST_PLAYBACK_ENDED_AT = "last_playback_ended_at";
    private static final String KEY_AUDIO_ROUTE = "audio_route";
    private static final String KEY_NETWORK_AVAILABLE = "network_available";
    private static final String KEY_LAST_UPDATED_AT = "last_updated_at";
    private static final String KEY_PENDING_LAUNCH = "pending_launch";
    private static final String KEY_OVERLAY_VISIBLE = "overlay_visible";
    private static final String KEY_PENDING_CONFIRMATION = "pending_confirmation";
    private static final String KEY_PENDING_RESUME_ACTION = "pending_resume_action";

    private AssistantStateStore() {}

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }

    public static void configureAssistant(Context context, String apiBaseUrl, String deviceId, String deviceName) {
        SharedPreferences.Editor editor = prefs(context).edit();
        editor.putString(KEY_API_BASE_URL, normalizeBaseUrl(apiBaseUrl));
        editor.putString(KEY_DEVICE_ID, sanitizeDeviceId(deviceId));
        editor.putString(KEY_DEVICE_NAME, sanitizeDeviceName(deviceName));
        editor.putString(KEY_LAST_UPDATED_AT, nowIso());
        editor.apply();
    }

    public static String getApiBaseUrl(Context context) {
        return prefs(context).getString(KEY_API_BASE_URL, "");
    }

    public static String getDeviceId(Context context) {
        return prefs(context).getString(KEY_DEVICE_ID, "jarvis-android");
    }

    public static String getDeviceName(Context context) {
        return prefs(context).getString(KEY_DEVICE_NAME, "Jarvis Android");
    }

    public static boolean isConfigured(Context context) {
        return !TextUtils.isEmpty(getApiBaseUrl(context)) && !TextUtils.isEmpty(getDeviceId(context));
    }

    public static void setServiceActive(Context context, boolean active) {
        prefs(context).edit()
            .putBoolean(KEY_SERVICE_ACTIVE, active)
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static boolean isServiceActive(Context context) {
        return prefs(context).getBoolean(KEY_SERVICE_ACTIVE, false);
    }

    public static void updateRuntimeState(Context context, String state, String status, boolean connected) {
        SharedPreferences.Editor editor = prefs(context).edit();
        if (!TextUtils.isEmpty(state)) {
            editor.putString(KEY_STATE, state);
        }
        if (!TextUtils.isEmpty(status)) {
            editor.putString(KEY_STATUS, status);
        }
        editor.putBoolean(KEY_CONNECTED, connected);
        editor.putString(KEY_LAST_UPDATED_AT, nowIso());
        editor.apply();
    }

    public static void updateSession(Context context, String sessionId, String status, boolean connected) {
        SharedPreferences.Editor editor = prefs(context).edit();
        editor.putString(KEY_SESSION_ID, sessionId == null ? "" : sessionId);
        if (!TextUtils.isEmpty(status)) {
            editor.putString(KEY_STATUS, status);
        }
        editor.putBoolean(KEY_CONNECTED, connected);
        editor.putString(KEY_LAST_UPDATED_AT, nowIso());
        editor.apply();
    }

    public static void updateWakeWord(Context context, String wakeWord) {
        prefs(context).edit()
            .putString(KEY_WAKE_WORD, TextUtils.isEmpty(wakeWord) ? "jarvis" : wakeWord.trim().toLowerCase())
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static void updatePartialTranscript(Context context, String text) {
        prefs(context).edit()
            .putString(KEY_PARTIAL_TRANSCRIPT, text == null ? "" : text)
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static void updateFinalTranscript(Context context, String text) {
        SharedPreferences.Editor editor = prefs(context).edit();
        editor.putString(KEY_PARTIAL_TRANSCRIPT, "");
        editor.putString(KEY_FINAL_TRANSCRIPT, text == null ? "" : text);
        editor.putString(KEY_LAST_UPDATED_AT, nowIso());
        editor.apply();
    }

    public static void updateResponseText(Context context, String text) {
        prefs(context).edit()
            .putString(KEY_RESPONSE_TEXT, text == null ? "" : text)
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static void updatePlayback(Context context, int queueDepth, String startedAt, String endedAt) {
        SharedPreferences.Editor editor = prefs(context).edit();
        editor.putInt(KEY_QUEUE_DEPTH, Math.max(0, queueDepth));
        if (startedAt != null) {
            editor.putString(KEY_LAST_PLAYBACK_STARTED_AT, startedAt);
        }
        if (endedAt != null) {
            editor.putString(KEY_LAST_PLAYBACK_ENDED_AT, endedAt);
        }
        editor.putString(KEY_LAST_UPDATED_AT, nowIso());
        editor.apply();
    }

    public static void setMuted(Context context, boolean muted) {
        prefs(context).edit()
            .putBoolean(KEY_MUTED, muted)
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static boolean isMuted(Context context) {
        return prefs(context).getBoolean(KEY_MUTED, false);
    }

    public static void setAudioRoute(Context context, String audioRoute) {
        prefs(context).edit()
            .putString(KEY_AUDIO_ROUTE, audioRoute == null ? "" : audioRoute)
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static void setNetworkAvailable(Context context, boolean available) {
        prefs(context).edit()
            .putBoolean(KEY_NETWORK_AVAILABLE, available)
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static void setOverlayVisible(Context context, boolean visible) {
        prefs(context).edit()
            .putBoolean(KEY_OVERLAY_VISIBLE, visible)
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static boolean isOverlayVisible(Context context) {
        return prefs(context).getBoolean(KEY_OVERLAY_VISIBLE, false);
    }

    public static void setLastError(Context context, String message) {
        prefs(context).edit()
            .putString(KEY_LAST_ERROR, message == null ? "" : message)
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static void clearLastError(Context context) {
        prefs(context).edit()
            .remove(KEY_LAST_ERROR)
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static void clearConversationState(Context context, boolean keepArmed) {
        SharedPreferences.Editor editor = prefs(context).edit();
        editor.remove(KEY_PARTIAL_TRANSCRIPT);
        editor.remove(KEY_FINAL_TRANSCRIPT);
        editor.remove(KEY_RESPONSE_TEXT);
        editor.remove(KEY_SESSION_ID);
        editor.remove(KEY_LAST_ERROR);
        editor.putBoolean(KEY_CONNECTED, false);
        editor.putInt(KEY_QUEUE_DEPTH, 0);
        editor.putString(KEY_LAST_PLAYBACK_STARTED_AT, "");
        editor.putString(KEY_LAST_PLAYBACK_ENDED_AT, "");
        editor.putString(KEY_STATUS, keepArmed ? "armed" : "stopped");
        editor.putString(KEY_STATE, keepArmed ? "armed" : "idle");
        editor.putString(KEY_LAST_UPDATED_AT, nowIso());
        editor.apply();
    }

    public static void setPendingLaunchContext(Context context, String route, String reason, String sharedText) {
        setPendingLaunchContext(context, route, reason, sharedText, "");
    }

    public static void setPendingLaunchContext(Context context, String route, String reason, String sharedText, String assistantAction) {
        try {
            String routeValue = TextUtils.isEmpty(route) ? "/voice" : route;
            String reasonValue = TextUtils.isEmpty(reason) ? "assistant" : reason;
            JSONObject payload = new JSONObject();
            payload.put("launchId", java.util.UUID.randomUUID().toString());
            payload.put("route", routeValue);
            payload.put("targetRoute", routeValue);
            payload.put("reason", reasonValue);
            payload.put("source", reasonValue);
            payload.put("sharedText", sharedText == null ? "" : sharedText);
            payload.put("assistantAction", assistantAction == null ? "" : assistantAction);
            payload.put("deliveryState", "pending");
            payload.put("createdAt", nowIso());
            payload.put("expiresAt", java.time.Instant.now().plusSeconds(900).toString());
            payload.put("timestamp", System.currentTimeMillis());
            prefs(context).edit().putString(KEY_PENDING_LAUNCH, payload.toString()).apply();
        } catch (Exception ignored) {
        }
    }

    public static JSObject consumePendingLaunchContext(Context context) {
        SharedPreferences preferences = prefs(context);
        String raw = preferences.getString(KEY_PENDING_LAUNCH, "");
        if (TextUtils.isEmpty(raw)) {
            return null;
        }
        preferences.edit().remove(KEY_PENDING_LAUNCH).apply();
        return parseLaunchContext(raw);
    }

    public static JSObject peekPendingLaunchContext(Context context) {
        return parseLaunchContext(prefs(context).getString(KEY_PENDING_LAUNCH, ""));
    }

    public static void clearPendingLaunchContext(Context context) {
        prefs(context).edit().remove(KEY_PENDING_LAUNCH).apply();
    }

    public static void setPendingResumeAction(Context context, String action) {
        setPendingResumeAction(context, action, "");
    }

    public static void setPendingResumeAction(Context context, String action, String blocker) {
        if (TextUtils.isEmpty(action)) {
            clearPendingResumeAction(context);
            return;
        }
        try {
            JSONObject payload = new JSONObject();
            payload.put("action", action);
            payload.put("blocker", blocker == null ? "" : blocker);
            payload.put("createdAt", nowIso());
            payload.put("expiresAt", Instant.now().plusMillis(PENDING_RESUME_ACTION_TTL_MS).toString());
            prefs(context).edit()
                .putString(KEY_PENDING_RESUME_ACTION, payload.toString())
                .putString(KEY_LAST_UPDATED_AT, nowIso())
                .apply();
        } catch (Exception ignored) {
        }
    }

    public static JSObject peekPendingResumeAction(Context context) {
        JSObject pendingResumeAction = parsePendingResumeAction(prefs(context).getString(KEY_PENDING_RESUME_ACTION, ""));
        if (isPendingResumeActionExpired(pendingResumeAction)) {
            clearPendingResumeAction(context);
            return null;
        }
        return pendingResumeAction;
    }

    public static void clearPendingResumeAction(Context context) {
        prefs(context).edit().remove(KEY_PENDING_RESUME_ACTION).apply();
    }

    public static void setPendingConfirmation(Context context, String action, String title, String description, String routeHint) {
        try {
            JSONObject payload = new JSONObject();
            payload.put("pendingActionId", java.util.UUID.randomUUID().toString());
            payload.put("action", action == null ? "" : action);
            payload.put("title", title == null ? "" : title);
            payload.put("description", description == null ? "" : description);
            payload.put("routeHint", routeHint == null ? "" : routeHint);
            payload.put("riskClass", "confirm_required");
            payload.put("source", "assistant_action");
            payload.put("createdAt", nowIso());
            prefs(context).edit()
                .putString(KEY_PENDING_CONFIRMATION, payload.toString())
                .putString(KEY_LAST_UPDATED_AT, nowIso())
                .apply();
        } catch (Exception ignored) {
        }
    }

    public static void clearPendingConfirmation(Context context) {
        prefs(context).edit()
            .remove(KEY_PENDING_CONFIRMATION)
            .putString(KEY_LAST_UPDATED_AT, nowIso())
            .apply();
    }

    public static JSObject buildCapabilities(Context context) {
        JSObject payload = new JSObject();
        boolean hasMic = hasPermission(context, Manifest.permission.RECORD_AUDIO);
        boolean hasNotificationPermission = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU
            || hasPermission(context, Manifest.permission.POST_NOTIFICATIONS);
        boolean notificationsEnabled = NotificationManagerCompat.from(context).areNotificationsEnabled();
        boolean hasNotifications = hasNotificationPermission && notificationsEnabled;
        boolean canShowOverlay = Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(context);
        boolean ignoresBatteryOptimizations = ignoresBatteryOptimizations(context);

        payload.put("configured", isConfigured(context));
        payload.put("serviceActive", isServiceActive(context));
        payload.put("hasMicrophonePermission", hasMic);
        payload.put("hasNotificationPermission", hasNotifications);
        payload.put("canShowOverlay", canShowOverlay);
        payload.put("ignoresBatteryOptimizations", ignoresBatteryOptimizations);
        payload.put("supportsQuickTile", Build.VERSION.SDK_INT >= Build.VERSION_CODES.N);
        payload.put("supportsShareTarget", true);
        payload.put("supportsDefaultAssistEntry", isDefaultAssistant(context));
        return payload;
    }

    public static JSObject buildSnapshot(Context context) {
        SharedPreferences preferences = prefs(context);
        String pendingConfirmationRaw = preferences.getString(KEY_PENDING_CONFIRMATION, "");
        JSObject pendingConfirmation = parsePendingConfirmation(pendingConfirmationRaw);
        if (isPendingConfirmationExpired(pendingConfirmation)) {
            clearPendingConfirmation(context);
            pendingConfirmation = null;
        }
        JSObject capabilities = buildCapabilities(context);
        String resolvedState = resolveRuntimeState(preferences);
        JSObject telemetry = new JSObject();
        telemetry.put("queueDepth", preferences.getInt(KEY_QUEUE_DEPTH, 0));
        telemetry.put("muted", preferences.getBoolean(KEY_MUTED, false));
        telemetry.put("lastPlaybackStartedAt", preferences.getString(KEY_LAST_PLAYBACK_STARTED_AT, ""));
        telemetry.put("lastPlaybackEndedAt", preferences.getString(KEY_LAST_PLAYBACK_ENDED_AT, ""));
        telemetry.put("lastError", preferences.getString(KEY_LAST_ERROR, ""));
        telemetry.put("audioRoute", preferences.getString(KEY_AUDIO_ROUTE, ""));
        telemetry.put("networkAvailable", preferences.getBoolean(KEY_NETWORK_AVAILABLE, hasActiveNetwork(context)));

        JSObject snapshot = new JSObject();
        snapshot.put("configured", isConfigured(context));
        snapshot.put("serviceActive", preferences.getBoolean(KEY_SERVICE_ACTIVE, false));
        snapshot.put("connected", preferences.getBoolean(KEY_CONNECTED, false));
        snapshot.put("state", resolvedState);
        snapshot.put("status", preferences.getString(KEY_STATUS, "idle"));
        snapshot.put("sessionId", preferences.getString(KEY_SESSION_ID, ""));
        snapshot.put("wakeWord", preferences.getString(KEY_WAKE_WORD, "jarvis"));
        snapshot.put("partialTranscript", preferences.getString(KEY_PARTIAL_TRANSCRIPT, ""));
        snapshot.put("finalTranscript", preferences.getString(KEY_FINAL_TRANSCRIPT, ""));
        snapshot.put("responseText", preferences.getString(KEY_RESPONSE_TEXT, ""));
        snapshot.put("lastError", preferences.getString(KEY_LAST_ERROR, ""));
        snapshot.put("updatedAt", preferences.getString(KEY_LAST_UPDATED_AT, ""));
        snapshot.put("overlayVisible", preferences.getBoolean(KEY_OVERLAY_VISIBLE, false));
        snapshot.put("pendingConfirmation", pendingConfirmation);
        snapshot.put("telemetry", telemetry);
        snapshot.put("capabilities", capabilities);
        snapshot.put(
            "launchReadiness",
            AssistantLaunchReadiness.toJson(
                AssistantLaunchReadiness.build(
                    capabilities.optBoolean("configured", false),
                    capabilities.optBoolean("hasMicrophonePermission", false),
                    capabilities.optBoolean("hasNotificationPermission", false),
                    capabilities.optBoolean("canShowOverlay", false),
                    capabilities.optBoolean("ignoresBatteryOptimizations", false),
                    capabilities.optBoolean("supportsDefaultAssistEntry", false),
                    pendingConfirmation != null
                )
            )
        );
        return snapshot;
    }

    private static String resolveRuntimeState(SharedPreferences preferences) {
        String rawState = preferences.getString(KEY_STATE, "idle");
        if (!TextUtils.isEmpty(rawState) && !"idle".equals(rawState)) {
            return rawState;
        }

        boolean connected = preferences.getBoolean(KEY_CONNECTED, false);
        boolean serviceActive = preferences.getBoolean(KEY_SERVICE_ACTIVE, false);
        String sessionId = preferences.getString(KEY_SESSION_ID, "");
        int queueDepth = preferences.getInt(KEY_QUEUE_DEPTH, 0);
        String finalTranscript = preferences.getString(KEY_FINAL_TRANSCRIPT, "");
        String partialTranscript = preferences.getString(KEY_PARTIAL_TRANSCRIPT, "");

        if (connected && !TextUtils.isEmpty(sessionId)) {
            if (queueDepth > 0) {
                return "speaking";
            }
            if (!TextUtils.isEmpty(finalTranscript)) {
                return "processing";
            }
            if (!TextUtils.isEmpty(partialTranscript)) {
                return "listening";
            }
            return "listening";
        }

        if (serviceActive) {
            return "armed";
        }

        return "idle";
    }

    private static boolean hasPermission(Context context, String permission) {
        return ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED;
    }

    private static boolean ignoresBatteryOptimizations(Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) {
            return true;
        }
        PowerManager powerManager = (PowerManager) context.getSystemService(Context.POWER_SERVICE);
        return powerManager != null && powerManager.isIgnoringBatteryOptimizations(context.getPackageName());
    }

    private static boolean hasActiveNetwork(Context context) {
        try {
            ConnectivityManager connectivityManager = (ConnectivityManager) context.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (connectivityManager == null) {
                return true;
            }
            Network activeNetwork = connectivityManager.getActiveNetwork();
            if (activeNetwork == null) {
                return false;
            }
            NetworkCapabilities capabilities = connectivityManager.getNetworkCapabilities(activeNetwork);
            return capabilities != null && capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
        } catch (Exception ignored) {
            return true;
        }
    }

    private static boolean isDefaultAssistant(Context context) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                RoleManager roleManager = context.getSystemService(RoleManager.class);
                if (roleManager != null && roleManager.isRoleAvailable(RoleManager.ROLE_ASSISTANT)) {
                    return roleManager.isRoleHeld(RoleManager.ROLE_ASSISTANT);
                }
            }
            String assistant = Settings.Secure.getString(context.getContentResolver(), "assistant");
            if (assistant != null && assistant.contains(context.getPackageName())) {
                return true;
            }
            Intent assistIntent = new Intent(Intent.ACTION_ASSIST);
            android.content.pm.ResolveInfo resolveInfo = context.getPackageManager().resolveActivity(assistIntent, PackageManager.MATCH_DEFAULT_ONLY);
            return resolveInfo != null
                && resolveInfo.activityInfo != null
                && context.getPackageName().equals(resolveInfo.activityInfo.packageName);
        } catch (Exception ignored) {
            return false;
        }
    }

    private static JSObject parseLaunchContext(String raw) {
        if (TextUtils.isEmpty(raw)) {
            return null;
        }
        try {
            JSONObject json = new JSONObject(raw);
            JSObject payload = new JSObject();
            payload.put("launchId", json.optString("launchId", ""));
            payload.put("route", json.optString("route", "/voice"));
            payload.put("targetRoute", json.optString("targetRoute", json.optString("route", "/voice")));
            payload.put("reason", json.optString("reason", "assistant"));
            payload.put("source", json.optString("source", json.optString("reason", "assistant")));
            payload.put("sharedText", json.optString("sharedText", ""));
            payload.put("assistantAction", json.optString("assistantAction", ""));
            payload.put("deliveryState", json.optString("deliveryState", "pending"));
            payload.put("createdAt", json.optString("createdAt", ""));
            payload.put("expiresAt", json.optString("expiresAt", ""));
            payload.put("timestamp", json.optLong("timestamp", System.currentTimeMillis()));
            return payload;
        } catch (Exception ignored) {
            return null;
        }
    }

    private static JSObject parsePendingConfirmation(String raw) {
        if (TextUtils.isEmpty(raw)) {
            return null;
        }
        try {
            JSONObject json = new JSONObject(raw);
            JSObject payload = new JSObject();
            payload.put("pendingActionId", json.optString("pendingActionId", ""));
            payload.put("action", json.optString("action", ""));
            payload.put("title", json.optString("title", ""));
            payload.put("description", json.optString("description", ""));
            payload.put("routeHint", json.optString("routeHint", ""));
            payload.put("riskClass", json.optString("riskClass", ""));
            payload.put("source", json.optString("source", ""));
            payload.put("createdAt", json.optString("createdAt", ""));
            return payload;
        } catch (Exception ignored) {
            return null;
        }
    }

    private static JSObject parsePendingResumeAction(String raw) {
        if (TextUtils.isEmpty(raw)) {
            return null;
        }
        try {
            JSONObject json = new JSONObject(raw);
            JSObject payload = new JSObject();
            payload.put("action", json.optString("action", ""));
            payload.put("blocker", json.optString("blocker", ""));
            payload.put("createdAt", json.optString("createdAt", ""));
            payload.put("expiresAt", json.optString("expiresAt", ""));
            return payload;
        } catch (Exception ignored) {
            return null;
        }
    }

    private static boolean isPendingConfirmationExpired(JSObject pendingConfirmation) {
        if (pendingConfirmation == null) {
            return false;
        }
        String createdAt = pendingConfirmation.getString("createdAt", "");
        if (TextUtils.isEmpty(createdAt)) {
            return false;
        }
        try {
            Instant created = Instant.parse(createdAt);
            return Instant.now().toEpochMilli() - created.toEpochMilli() > PENDING_CONFIRMATION_TTL_MS;
        } catch (Exception ignored) {
            return false;
        }
    }

    private static boolean isPendingResumeActionExpired(JSObject pendingResumeAction) {
        if (pendingResumeAction == null) {
            return false;
        }
        String expiresAt = pendingResumeAction.getString("expiresAt", "");
        if (TextUtils.isEmpty(expiresAt)) {
            return false;
        }
        try {
            Instant expires = Instant.parse(expiresAt);
            return Instant.now().isAfter(expires);
        } catch (Exception ignored) {
            return false;
        }
    }

    private static String normalizeBaseUrl(String apiBaseUrl) {
        String value = apiBaseUrl == null ? "" : apiBaseUrl.trim();
        if (TextUtils.isEmpty(value)) {
            return "";
        }
        while (value.endsWith("/")) {
            value = value.substring(0, value.length() - 1);
        }
        return value;
    }

    private static String sanitizeDeviceId(String deviceId) {
        String candidate = deviceId == null ? "" : deviceId.trim();
        return TextUtils.isEmpty(candidate) ? "jarvis-android" : candidate;
    }

    private static String sanitizeDeviceName(String deviceName) {
        String candidate = deviceName == null ? "" : deviceName.trim();
        return TextUtils.isEmpty(candidate) ? "Jarvis Android" : candidate;
    }

    private static String nowIso() {
        return java.time.Instant.now().toString();
    }
}
