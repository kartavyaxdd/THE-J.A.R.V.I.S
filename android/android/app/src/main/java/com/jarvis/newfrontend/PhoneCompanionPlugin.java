package com.jarvis.newfrontend;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import androidx.core.content.ContextCompat;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.lang.ref.WeakReference;

@CapacitorPlugin(
    name = "PhoneCompanion",
    permissions = {
        @Permission(strings = { Manifest.permission.READ_PHONE_STATE }, alias = "phoneState"),
        @Permission(strings = { Manifest.permission.READ_CONTACTS }, alias = "contacts"),
        @Permission(strings = { Manifest.permission.POST_NOTIFICATIONS }, alias = "notifications"),
    }
)
public class PhoneCompanionPlugin extends Plugin {
    private static WeakReference<PhoneCompanionPlugin> activeInstance = new WeakReference<>(null);

    @Override
    public void load() {
        super.load();
        activeInstance = new WeakReference<>(this);
        notifyCapabilitiesChanged();
    }

    @Override
    protected void handleOnResume() {
        super.handleOnResume();
        notifyCapabilitiesChanged();
        JSObject latestEvent = PhoneCompanionStateStore.getFreshLatestEvent(getContext());
        if (latestEvent != null) {
            dispatchNativeEvent(latestEvent);
        }
    }

    @Override
    protected void handleOnDestroy() {
        super.handleOnDestroy();
        PhoneCompanionPlugin instance = activeInstance.get();
        if (instance == this) {
            activeInstance = new WeakReference<>(null);
        }
    }

    @PluginMethod
    public void startMonitoring(PluginCall call) {
        PhoneCompanionStateStore.setMonitoringEnabled(getContext(), true);
        notifyCapabilitiesChanged();
        JSObject payload = new JSObject();
        payload.put("capabilities", PhoneCompanionStateStore.buildCapabilities(getContext()));
        JSObject event = PhoneCompanionStateStore.getFreshLatestEvent(getContext());
        if (event != null) {
            payload.put("event", event);
        }
        call.resolve(payload);
    }

    @PluginMethod
    public void stopMonitoring(PluginCall call) {
        PhoneCompanionStateStore.setMonitoringEnabled(getContext(), false);
        stopForegroundCompanionService(getContext());
        notifyCapabilitiesChanged();
        JSObject payload = new JSObject();
        payload.put("capabilities", PhoneCompanionStateStore.buildCapabilities(getContext()));
        call.resolve(payload);
    }

    @PluginMethod
    public void getCapabilities(PluginCall call) {
        JSObject payload = new JSObject();
        payload.put("capabilities", PhoneCompanionStateStore.buildCapabilities(getContext()));
        call.resolve(payload);
    }

    @PluginMethod
    public void requestCompanionPermissions(PluginCall call) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
            requestPermissionForAliases(new String[] { "phoneState", "contacts" }, call, "permissionsCallback");
            return;
        }
        requestPermissionForAliases(new String[] { "phoneState", "contacts", "notifications" }, call, "permissionsCallback");
    }

    @PermissionCallback
    private void permissionsCallback(PluginCall call) {
        JSObject payload = new JSObject();
        payload.put("capabilities", PhoneCompanionStateStore.buildCapabilities(getContext()));
        call.resolve(payload);
        notifyCapabilitiesChanged();
    }

    @PluginMethod
    public void requestOverlayPermission(PluginCall call) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            Intent intent = new Intent(
                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                Uri.parse("package:" + getContext().getPackageName())
            );
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(intent);
        }
        JSObject payload = new JSObject();
        payload.put("capabilities", PhoneCompanionStateStore.buildCapabilities(getContext()));
        call.resolve(payload);
        notifyCapabilitiesChanged();
    }

    @PluginMethod
    public void requestNotificationAccess(PluginCall call) {
        Intent intent = new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS);
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        getContext().startActivity(intent);
        JSObject payload = new JSObject();
        payload.put("capabilities", PhoneCompanionStateStore.buildCapabilities(getContext()));
        call.resolve(payload);
        notifyCapabilitiesChanged();
    }

    @PluginMethod
    public void getPendingCallEvent(PluginCall call) {
        JSObject payload = new JSObject();
        JSObject event = PhoneCompanionStateStore.getFreshPendingEvent(getContext());
        payload.put("hasEvent", event != null);
        if (event != null) {
            payload.put("event", event);
        }
        call.resolve(payload);
    }

    @PluginMethod
    public void clearPendingCallEvent(PluginCall call) {
        PhoneCompanionStateStore.clearPendingEvent(getContext());
        call.resolve();
    }

    @PluginMethod
    public void startForegroundService(PluginCall call) {
        String title = call.getString("title", "JARVIS Companion");
        String status = call.getString("status", "Phone companion is active");
        String actionLabel = call.getString("actionLabel", "Dismiss");
        startForegroundCompanionService(getContext(), title, status, actionLabel);
        call.resolve();
    }

    @PluginMethod
    public void updateForegroundService(PluginCall call) {
        String title = call.getString("title", "JARVIS Companion");
        String status = call.getString("status", "Phone companion is active");
        String actionLabel = call.getString("actionLabel", "Dismiss");
        startForegroundCompanionService(getContext(), title, status, actionLabel);
        call.resolve();
    }

    @PluginMethod
    public void stopForegroundService(PluginCall call) {
        stopForegroundCompanionService(getContext());
        call.resolve();
    }

    static void startForegroundCompanionService(Context context, String title, String status, String actionLabel) {
        Intent intent = new Intent(context, JarvisCallForegroundService.class);
        intent.setAction(JarvisCallForegroundService.ACTION_START);
        intent.putExtra("title", title);
        intent.putExtra("status", status);
        intent.putExtra("actionLabel", actionLabel);
        ContextCompat.startForegroundService(context, intent);
    }

    static void stopForegroundCompanionService(Context context) {
        Intent intent = new Intent(context, JarvisCallForegroundService.class);
        intent.setAction(JarvisCallForegroundService.ACTION_STOP);
        context.startService(intent);
    }

    static void dispatchNativeEvent(JSObject event) {
        PhoneCompanionPlugin instance = activeInstance.get();
        if (instance == null || event == null) {
            return;
        }
        String state = event.has("state") ? event.optString("state", "") : "";
        String eventName;
        switch (state) {
            case "ringing":
                eventName = "call_ringing";
                break;
            case "offhook":
                eventName = "call_started";
                break;
            case "ended":
                eventName = "call_ended";
                break;
            default:
                eventName = "call_state";
                break;
        }
        instance.notifyListeners(eventName, event, true);
    }

    private void notifyCapabilitiesChanged() {
        JSObject capabilities = PhoneCompanionStateStore.buildCapabilities(getContext());
        notifyListeners("capabilities_changed", capabilities, true);
        notifyListeners("overlay_permission_changed", capabilities, true);
    }
}
