package com.jarvis.newfrontend;

import android.app.role.RoleManager;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.text.TextUtils;

public final class AssistantSetupNavigator {
    private AssistantSetupNavigator() {}

    public static String nextBlocker(Context context) {
        org.json.JSONObject snapshot = AssistantStateStore.buildSnapshot(context);
        org.json.JSONObject launchReadiness = snapshot.optJSONObject("launchReadiness");
        if (launchReadiness == null) {
            return "";
        }
        org.json.JSONArray blockers = launchReadiness.optJSONArray("blockers");
        if (blockers == null || blockers.length() == 0) {
            return "";
        }
        return blockers.optString(0, "");
    }

    public static boolean isBlockerResolved(Context context, String blocker) {
        String normalized = blocker == null ? "" : blocker.trim().toLowerCase();
        if (TextUtils.isEmpty(normalized)) {
            return true;
        }
        org.json.JSONObject snapshot = AssistantStateStore.buildSnapshot(context);
        org.json.JSONObject launchReadiness = snapshot.optJSONObject("launchReadiness");
        if (launchReadiness == null) {
            return false;
        }
        org.json.JSONArray blockers = launchReadiness.optJSONArray("blockers");
        if (blockers == null) {
            return true;
        }
        for (int index = 0; index < blockers.length(); index += 1) {
            if (normalized.equalsIgnoreCase(blockers.optString(index, ""))) {
                return false;
            }
        }
        return true;
    }

    public static void openNextSetupStep(Context context) {
        openBlocker(context, nextBlocker(context));
    }

    public static void openBlocker(Context context, String blocker) {
        String normalized = blocker == null ? "" : blocker.trim().toLowerCase();
        switch (normalized) {
            case "backend":
                AssistantActionBroker.launchRoute(context, "/settings", "assistant_setup_backend", "");
                return;
            case "microphone":
                openAppDetailsSettings(context);
                return;
            case "notifications":
                openNotificationSettings(context);
                return;
            case "overlay":
                openOverlaySettings(context);
                return;
            case "battery":
                openBatterySettings(context);
                return;
            case "default_assistant":
                openDefaultAssistantSettings(context);
                return;
            default:
                AssistantActionBroker.launchRoute(context, "/settings", "assistant_setup", "");
        }
    }

    public static void openOverlaySettings(Context context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            Intent intent = new Intent(
                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                Uri.parse("package:" + context.getPackageName())
            );
            launchActivity(context, intent);
            return;
        }
        openAppDetailsSettings(context);
    }

    public static void openBatterySettings(Context context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            Intent directRequest = new Intent(
                Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                Uri.parse("package:" + context.getPackageName())
            );
            if (canResolve(context, directRequest)) {
                launchActivity(context, directRequest);
                return;
            }
            Intent batterySettings = new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
            if (canResolve(context, batterySettings)) {
                launchActivity(context, batterySettings);
                return;
            }
        }
        openAppDetailsSettings(context);
    }

    public static void openNotificationSettings(Context context) {
        Intent intent = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
        intent.putExtra(Settings.EXTRA_APP_PACKAGE, context.getPackageName());
        if (canResolve(context, intent)) {
            launchActivity(context, intent);
            return;
        }
        openAppDetailsSettings(context);
    }

    public static void openDefaultAssistantSettings(Context context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            RoleManager roleManager = context.getSystemService(RoleManager.class);
            if (roleManager != null && roleManager.isRoleAvailable(RoleManager.ROLE_ASSISTANT)) {
                Intent intent = roleManager.createRequestRoleIntent(RoleManager.ROLE_ASSISTANT);
                if (canResolve(context, intent)) {
                    launchActivity(context, intent);
                    return;
                }
            }
        }

        Intent defaultApps = new Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS);
        if (canResolve(context, defaultApps)) {
            launchActivity(context, defaultApps);
            return;
        }

        Intent voiceInput = new Intent(Settings.ACTION_VOICE_INPUT_SETTINGS);
        if (canResolve(context, voiceInput)) {
            launchActivity(context, voiceInput);
            return;
        }

        openAppDetailsSettings(context);
    }

    public static String blockerCtaLabel(String blocker) {
        if (TextUtils.isEmpty(blocker)) {
            return "Fix setup";
        }
        switch (blocker) {
            case "backend":
                return "Open backend";
            case "microphone":
                return "Grant microphone";
            case "notifications":
                return "Enable notifications";
            case "overlay":
                return "Enable overlay";
            case "battery":
                return "Allow background";
            case "default_assistant":
                return "Set default assistant";
            default:
                return "Fix setup";
        }
    }

    private static void openAppDetailsSettings(Context context) {
        Intent intent = new Intent(
            Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
            Uri.parse("package:" + context.getPackageName())
        );
        launchActivity(context, intent);
    }

    private static void launchActivity(Context context, Intent intent) {
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        context.startActivity(intent);
    }

    private static boolean canResolve(Context context, Intent intent) {
        return intent.resolveActivity(context.getPackageManager()) != null;
    }
}
