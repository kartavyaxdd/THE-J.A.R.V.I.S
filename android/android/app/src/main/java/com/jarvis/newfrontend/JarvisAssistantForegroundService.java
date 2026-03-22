package com.jarvis.newfrontend;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;

import androidx.core.content.ContextCompat;
import androidx.core.app.NotificationCompat;

import com.getcapacitor.JSObject;

import org.json.JSONObject;

public class JarvisAssistantForegroundService extends Service {
    public static final String ACTION_START_SERVICE = "com.jarvis.newfrontend.START_ASSISTANT_FOREGROUND";
    public static final String ACTION_STOP_SERVICE = "com.jarvis.newfrontend.STOP_ASSISTANT_FOREGROUND";
    public static final String ACTION_REFRESH_NOTIFICATION = "com.jarvis.newfrontend.REFRESH_ASSISTANT_FOREGROUND";
    public static final String ACTION_START_VOICE = "com.jarvis.newfrontend.START_ASSISTANT_VOICE";
    public static final String ACTION_SHOW_OVERLAY = "com.jarvis.newfrontend.SHOW_ASSISTANT_OVERLAY";
    public static final String ACTION_OPEN_CHAT = "com.jarvis.newfrontend.OPEN_ASSISTANT_CHAT";
    public static final String ACTION_OPEN_DESKTOP = "com.jarvis.newfrontend.OPEN_ASSISTANT_DESKTOP";
    public static final String ACTION_OPEN_SETTINGS = "com.jarvis.newfrontend.OPEN_ASSISTANT_SETTINGS";
    public static final String ACTION_FIX_SETUP = "com.jarvis.newfrontend.FIX_ASSISTANT_SETUP";
    public static final String ACTION_OPEN_PENDING_ROUTE = "com.jarvis.newfrontend.OPEN_ASSISTANT_PENDING_ROUTE";
    public static final String ACTION_CONFIRM_PENDING = "com.jarvis.newfrontend.CONFIRM_ASSISTANT_PENDING";
    public static final String ACTION_REJECT_PENDING = "com.jarvis.newfrontend.REJECT_ASSISTANT_PENDING";

    private static final String CHANNEL_ID = "jarvis_assistant_channel";
    private static final int NOTIFICATION_ID = 6202;

    public static void startService(Context context, String action) {
        Intent intent = new Intent(context, JarvisAssistantForegroundService.class);
        intent.setAction(action);
        ContextCompat.startForegroundService(context, intent);
    }

    public static void requestRefresh(Context context) {
        startService(context, ACTION_REFRESH_NOTIFICATION);
    }

    @Override
    public void onCreate() {
        super.onCreate();
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent != null ? intent.getAction() : ACTION_START_SERVICE;
        AssistantRuntimeManager runtimeManager = AssistantRuntimeManager.getInstance(this);

        if (ACTION_STOP_SERVICE.equals(action)) {
            AssistantOverlayService.hideOverlay(this);
            runtimeManager.stopAssistant();
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
            return START_NOT_STICKY;
        }

        if (ACTION_REFRESH_NOTIFICATION.equals(action)) {
            // Keep notification updates side-effect free so runtime state is not reset
            // while a voice session is still connecting.
        } else if (ACTION_START_VOICE.equals(action)) {
            AssistantOverlayService.hideOverlay(this);
            runtimeManager.startAssistant();
            runtimeManager.startVoiceSession();
            AssistantActionBroker.launchRoute(this, "/voice", "notification_talk", "");
        } else if (ACTION_SHOW_OVERLAY.equals(action)) {
            runtimeManager.startAssistant();
            AssistantOverlayService.showOverlay(this);
        } else if (ACTION_OPEN_CHAT.equals(action)) {
            AssistantOverlayService.hideOverlay(this);
            runtimeManager.startAssistant();
            AssistantActionBroker.launchRoute(this, "/chat", "notification_type", "");
        } else if (ACTION_OPEN_DESKTOP.equals(action)) {
            AssistantOverlayService.hideOverlay(this);
            runtimeManager.startAssistant();
            AssistantActionBroker.launchRoute(this, "/desktop", "notification_desktop", "");
        } else if (ACTION_OPEN_SETTINGS.equals(action)) {
            AssistantOverlayService.hideOverlay(this);
            runtimeManager.startAssistant();
            AssistantActionBroker.launchRoute(this, "/settings", "notification_setup", "");
        } else if (ACTION_FIX_SETUP.equals(action)) {
            AssistantOverlayService.hideOverlay(this);
            runtimeManager.startAssistant();
            AssistantSetupNavigator.openNextSetupStep(this);
        } else if (ACTION_OPEN_PENDING_ROUTE.equals(action)) {
            AssistantOverlayService.hideOverlay(this);
            runtimeManager.startAssistant();
            openPendingRoute();
        } else if (ACTION_CONFIRM_PENDING.equals(action)) {
            AssistantActionBroker.confirmPending(this);
            AssistantPlugin.notifyAssistantState();
        } else if (ACTION_REJECT_PENDING.equals(action)) {
            AssistantActionBroker.rejectPending(this);
            AssistantPlugin.notifyAssistantState();
        } else {
            runtimeManager.startAssistant();
        }

        startForeground(NOTIFICATION_ID, buildNotification());
        JarvisAssistantTileService.requestRefresh(this);
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID,
                "Jarvis Assistant",
                NotificationManager.IMPORTANCE_DEFAULT
            );
            channel.setDescription("Always-available assistant controls for JARVIS");
            NotificationManager manager = getSystemService(NotificationManager.class);
            if (manager != null) {
                manager.createNotificationChannel(channel);
            }
        }
    }

    private Notification buildNotification() {
        JSObject snapshot = AssistantStateStore.buildSnapshot(this);
        String state = snapshot.getString("state", "idle");
        JSONObject pendingConfirmation = snapshot.optJSONObject("pendingConfirmation");
        JSONObject launchReadiness = snapshot.optJSONObject("launchReadiness");
        String title = "J.A.R.V.I.S";
        String text;
        if (pendingConfirmation != null) {
            title = pendingConfirmation.optString("title", "Confirmation required");
            text = pendingConfirmation.optString("description", "Jarvis is waiting for your approval.");
        } else {
            switch (state) {
                case "connecting":
                    text = "Connecting voice session";
                    break;
                case "listening":
                    text = "Listening for you";
                    break;
                case "processing":
                case "thinking_fast":
                    text = "Thinking through your request";
                    break;
                case "speaking":
                    text = "Speaking now";
                    break;
                case "error":
                    text = snapshot.getString("lastError", "Assistant error");
                    break;
                case "armed":
                    text = launchReadinessSummary(launchReadiness);
                    break;
                default:
                    text = AssistantStateStore.isServiceActive(this) ? launchReadinessSummary(launchReadiness) : "Assistant standby";
                    break;
            }
        }

        PendingIntent primaryPendingIntent = buildPrimaryIntent(launchReadiness, pendingConfirmation);
        PendingIntent talkPendingIntent = buildRoutePendingIntent(
            10,
            "/voice",
            "notification_talk",
            "",
            ""
        );

        PendingIntent chatPendingIntent = buildRoutePendingIntent(
            11,
            "/chat",
            "notification_type",
            "",
            ""
        );

        PendingIntent desktopPendingIntent = buildRoutePendingIntent(
            12,
            "/desktop",
            "notification_desktop",
            "",
            ""
        );

        Intent stopIntent = new Intent(this, JarvisAssistantForegroundService.class);
        stopIntent.setAction(ACTION_STOP_SERVICE);
        PendingIntent stopPendingIntent = PendingIntent.getService(
            this,
            13,
            stopIntent,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        Intent overlayIntent = new Intent(this, JarvisAssistantForegroundService.class);
        overlayIntent.setAction(ACTION_SHOW_OVERLAY);
        PendingIntent overlayPendingIntent = PendingIntent.getService(
            this,
            14,
            overlayIntent,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        PendingIntent settingsPendingIntent = buildRoutePendingIntent(
            15,
            "/settings",
            "notification_setup",
            "",
            ""
        );

        Intent openPendingRouteIntent = new Intent(this, JarvisAssistantForegroundService.class);
        openPendingRouteIntent.setAction(ACTION_OPEN_PENDING_ROUTE);
        PendingIntent openPendingRoutePendingIntent = PendingIntent.getService(
            this,
            16,
            openPendingRouteIntent,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        Intent confirmIntent = new Intent(this, JarvisAssistantForegroundService.class);
        confirmIntent.setAction(ACTION_CONFIRM_PENDING);
        PendingIntent confirmPendingIntent = PendingIntent.getService(
            this,
            17,
            confirmIntent,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        Intent rejectIntent = new Intent(this, JarvisAssistantForegroundService.class);
        rejectIntent.setAction(ACTION_REJECT_PENDING);
        PendingIntent rejectPendingIntent = PendingIntent.getService(
            this,
            18,
            rejectIntent,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        NotificationCompat.Builder builder = new NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle(title)
            .setContentText(text)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentIntent(primaryPendingIntent)
            .setOngoing(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setStyle(new NotificationCompat.BigTextStyle().bigText(text));

        if (pendingConfirmation != null) {
            builder
                .addAction(android.R.drawable.ic_menu_view, "Review", openPendingRoutePendingIntent)
                .addAction(android.R.drawable.checkbox_on_background, "Confirm", confirmPendingIntent)
                .addAction(android.R.drawable.ic_menu_close_clear_cancel, "Dismiss", rejectPendingIntent);
            return builder.build();
        }

        builder
            .addAction(
                android.R.drawable.ic_btn_speak_now,
                launchReadiness != null && !launchReadiness.optBoolean("quickStartAvailable", false) ? "Fix Setup" : "Talk",
                launchReadiness != null && !launchReadiness.optBoolean("quickStartAvailable", false) ? settingsPendingIntent : talkPendingIntent
            )
            .addAction(android.R.drawable.ic_menu_edit, "Type", chatPendingIntent)
            .addAction(
                android.R.drawable.ic_menu_view,
                launchReadiness != null && !launchReadiness.optBoolean("quickStartAvailable", false) ? "Settings" : "Desktop",
                launchReadiness != null && !launchReadiness.optBoolean("quickStartAvailable", false) ? settingsPendingIntent : desktopPendingIntent
            )
            .addAction(android.R.drawable.ic_menu_close_clear_cancel, "Stop", stopPendingIntent);

        if (launchReadiness != null && "show_overlay".equals(launchReadiness.optString("preferredEntryAction", ""))) {
            builder.addAction(android.R.drawable.ic_menu_crop, "Overlay", overlayPendingIntent);
        }
        return builder.build();
    }

    private PendingIntent buildPrimaryIntent(JSONObject launchReadiness, JSONObject pendingConfirmation) {
        String preferredAction = pendingConfirmation != null
            ? "open_pending_confirmation"
            : launchReadiness != null
                ? launchReadiness.optString("preferredEntryAction", "open_settings")
                : "open_settings";
        String action;
        switch (preferredAction) {
            case "show_overlay":
                action = ACTION_SHOW_OVERLAY;
                break;
            case "start_voice":
                return buildRoutePendingIntent(19, "/voice", "notification_primary_talk", "", "");
            case "open_pending_confirmation":
                action = ACTION_OPEN_PENDING_ROUTE;
                break;
            case "open_settings":
            default:
                return buildRoutePendingIntent(19, "/settings", "notification_primary_setup", "", "");
        }

        Intent intent = new Intent(this, JarvisAssistantForegroundService.class);
        intent.setAction(action);
        return PendingIntent.getService(
            this,
            19,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );
    }

    private PendingIntent buildRoutePendingIntent(int requestCode, String route, String reason, String sharedText, String assistantAction) {
        Intent intent = AssistantActionBroker.buildLaunchIntent(this, route, reason, sharedText, assistantAction);
        return PendingIntent.getActivity(
            this,
            requestCode,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );
    }

    private void openPendingRoute() {
        JSObject snapshot = AssistantStateStore.buildSnapshot(this);
        JSONObject pendingConfirmation = snapshot.optJSONObject("pendingConfirmation");
        if (pendingConfirmation == null) {
            AssistantActionBroker.launchRoute(this, "/settings", "assistant_confirmation_missing", "");
            return;
        }
        String routeHint = pendingConfirmation.optString("routeHint", "/settings");
        AssistantActionBroker.launchRoute(this, routeHint, "assistant_confirmation_pending", "");
    }

    private String launchReadinessSummary(JSONObject launchReadiness) {
        if (launchReadiness == null) {
            return "Assistant standby";
        }
        return launchReadiness.optString("summary", "Assistant standby");
    }
}
