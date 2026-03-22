package com.jarvis.newfrontend;

import android.Manifest;
import android.os.Build;
import android.provider.Settings;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.lang.ref.WeakReference;

@CapacitorPlugin(
    name = "JarvisAssistant",
    permissions = {
        @Permission(strings = { Manifest.permission.RECORD_AUDIO }, alias = "microphone"),
        @Permission(strings = { Manifest.permission.POST_NOTIFICATIONS }, alias = "notifications"),
    }
)
public class AssistantPlugin extends Plugin {
    private static WeakReference<AssistantPlugin> activeInstance = new WeakReference<>(null);

    @Override
    public void load() {
        super.load();
        activeInstance = new WeakReference<>(this);
        notifyAssistantState();
    }

    @Override
    protected void handleOnResume() {
        super.handleOnResume();
        handlePendingResumeAction();
        notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(getContext());
        JSObject launchContext = AssistantStateStore.peekPendingLaunchContext(getContext());
        if (launchContext != null) {
            notifyListeners("launch_context", launchContext, true);
        }
    }

    @Override
    protected void handleOnDestroy() {
        super.handleOnDestroy();
        AssistantPlugin instance = activeInstance.get();
        if (instance == this) {
            activeInstance = new WeakReference<>(null);
        }
    }

    @PluginMethod
    public void configureAssistant(PluginCall call) {
        String apiBaseUrl = call.getString("apiBaseUrl", "");
        String deviceId = call.getString("deviceId", "jarvis-android");
        String deviceName = call.getString("deviceName", "Jarvis Android");
        AssistantStateStore.configureAssistant(getContext(), apiBaseUrl, deviceId, deviceName);
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
        notifyAssistantState();
    }

    @PluginMethod
    public void requestAssistantPermissions(PluginCall call) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
            requestPermissionForAlias("microphone", call, "permissionsCallback");
            return;
        }
        requestPermissionForAliases(new String[] { "microphone", "notifications" }, call, "permissionsCallback");
    }

    @PermissionCallback
    private void permissionsCallback(PluginCall call) {
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
        notifyAssistantState();
    }

    @PluginMethod
    public void requestOverlayPermission(PluginCall call) {
        if (call.getBoolean("showAfterGrant", false)) {
            AssistantStateStore.setPendingResumeAction(getContext(), "show_overlay", "overlay");
        } else {
            AssistantStateStore.clearPendingResumeAction(getContext());
        }
        AssistantSetupNavigator.openOverlaySettings(getContext());
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
    }

    @PluginMethod
    public void requestBatteryOptimizationSettings(PluginCall call) {
        AssistantStateStore.setPendingResumeAction(getContext(), "refresh_setup", "battery");
        AssistantSetupNavigator.openBatterySettings(getContext());
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
    }

    @PluginMethod
    public void requestNotificationSettings(PluginCall call) {
        AssistantStateStore.setPendingResumeAction(getContext(), "refresh_setup", "notifications");
        AssistantSetupNavigator.openNotificationSettings(getContext());
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
    }

    @PluginMethod
    public void requestDefaultAssistantSettings(PluginCall call) {
        AssistantStateStore.setPendingResumeAction(getContext(), "refresh_setup", "default_assistant");
        AssistantSetupNavigator.openDefaultAssistantSettings(getContext());
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
    }

    @PluginMethod
    public void getAssistantState(PluginCall call) {
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
    }

    @PluginMethod
    public void getPendingLaunchContext(PluginCall call) {
        JSObject payload = new JSObject();
        JSObject launchContext = AssistantStateStore.peekPendingLaunchContext(getContext());
        payload.put("hasLaunchContext", launchContext != null);
        if (launchContext != null) {
            payload.put("launchContext", launchContext);
        }
        call.resolve(payload);
    }

    @PluginMethod
    public void consumePendingLaunchContext(PluginCall call) {
        JSObject payload = new JSObject();
        JSObject launchContext = AssistantStateStore.consumePendingLaunchContext(getContext());
        payload.put("hasLaunchContext", launchContext != null);
        if (launchContext != null) {
            payload.put("launchContext", launchContext);
        }
        call.resolve(payload);
    }

    @PluginMethod
    public void clearPendingLaunchContext(PluginCall call) {
        AssistantStateStore.clearPendingLaunchContext(getContext());
        call.resolve();
    }

    @PluginMethod
    public void startAssistant(PluginCall call) {
        AssistantRuntimeManager.getInstance(getContext()).startAssistant();
        JarvisAssistantForegroundService.startService(getContext(), JarvisAssistantForegroundService.ACTION_START_SERVICE);
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
        notifyAssistantState();
    }

    @PluginMethod
    public void stopAssistant(PluginCall call) {
        AssistantRuntimeManager.getInstance(getContext()).stopAssistant();
        JarvisAssistantForegroundService.startService(getContext(), JarvisAssistantForegroundService.ACTION_STOP_SERVICE);
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
        notifyAssistantState();
    }

    @PluginMethod
    public void summonAssistant(PluginCall call) {
        String mode = call.getString("mode", "voice");
        AssistantRuntimeManager.getInstance(getContext()).summonAssistant(mode);
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
    }

    @PluginMethod
    public void dismissAssistant(PluginCall call) {
        AssistantOverlayService.hideOverlay(getContext());
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
    }

    @PluginMethod
    public void startVoiceSession(PluginCall call) {
        AssistantRuntimeManager.getInstance(getContext()).startVoiceSession();
        JarvisAssistantForegroundService.startService(getContext(), JarvisAssistantForegroundService.ACTION_START_SERVICE);
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
        notifyAssistantState();
    }

    @PluginMethod
    public void stopVoiceSession(PluginCall call) {
        AssistantRuntimeManager.getInstance(getContext()).stopVoiceSession();
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
        notifyAssistantState();
    }

    @PluginMethod
    public void interruptVoice(PluginCall call) {
        AssistantRuntimeManager.getInstance(getContext()).interruptVoice();
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
        notifyAssistantState();
    }

    @PluginMethod
    public void setMuted(PluginCall call) {
        AssistantRuntimeManager.getInstance(getContext()).setMuted(call.getBoolean("muted", false));
        call.resolve(AssistantStateStore.buildSnapshot(getContext()));
        notifyAssistantState();
    }

    @PluginMethod
    public void getCapabilityMatrix(PluginCall call) {
        call.resolve(AssistantActionBroker.buildCapabilityMatrix(getContext()));
    }

    @PluginMethod
    public void getAuditTrail(PluginCall call) {
        int limit = call.getInt("limit", 12);
        JSObject payload = new JSObject();
        payload.put("items", AssistantAuditStore.recent(getContext(), Math.max(1, Math.min(limit, 50))));
        call.resolve(payload);
    }

    @PluginMethod
    public void executeAction(PluginCall call) {
        String action = call.getString("action", "");
        JSObject payload = call.getObject("payload", new JSObject());
        call.resolve(AssistantActionBroker.execute(getContext(), action, payload));
        notifyAssistantState();
    }

    @PluginMethod
    public void confirmPendingAction(PluginCall call) {
        call.resolve(AssistantActionBroker.confirmPending(getContext()));
        notifyAssistantState();
    }

    @PluginMethod
    public void rejectPendingAction(PluginCall call) {
        call.resolve(AssistantActionBroker.rejectPending(getContext()));
        notifyAssistantState();
    }

    static void notifyAssistantState() {
        AssistantPlugin instance = activeInstance.get();
        if (instance == null) {
            return;
        }
        instance.notifyListeners("assistant_state", AssistantStateStore.buildSnapshot(instance.getContext()), true);
        JarvisAssistantTileService.requestRefresh(instance.getContext());
    }

    static void notifyLaunchContext(JSObject launchContext) {
        AssistantPlugin instance = activeInstance.get();
        if (instance == null || launchContext == null) {
            return;
        }
        instance.notifyListeners("launch_context", launchContext, true);
    }

    private void handlePendingResumeAction() {
        JSObject pendingResumeAction = AssistantStateStore.peekPendingResumeAction(getContext());
        if (pendingResumeAction == null) {
            return;
        }
        String action = pendingResumeAction.getString("action", "");
        String blocker = pendingResumeAction.getString("blocker", "");
        if ("show_overlay".equals(action)) {
            boolean canShowOverlay = Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(getContext());
            if (!canShowOverlay) {
                return;
            }
            AssistantStateStore.clearPendingResumeAction(getContext());
            AssistantRuntimeManager.getInstance(getContext()).startAssistant();
            JarvisAssistantForegroundService.startService(getContext(), JarvisAssistantForegroundService.ACTION_START_SERVICE);
            AssistantOverlayService.showOverlay(getContext());
            return;
        }
        if ("refresh_setup".equals(action)) {
            if (AssistantSetupNavigator.isBlockerResolved(getContext(), blocker)) {
                AssistantStateStore.clearPendingResumeAction(getContext());
            }
        }
    }
}
