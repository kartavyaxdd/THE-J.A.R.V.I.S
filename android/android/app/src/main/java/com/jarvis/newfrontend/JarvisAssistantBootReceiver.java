package com.jarvis.newfrontend;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public class JarvisAssistantBootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || intent.getAction() == null) {
            return;
        }
        String action = intent.getAction();
        if (!Intent.ACTION_BOOT_COMPLETED.equals(action)
            && !Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)
            && !Intent.ACTION_LOCKED_BOOT_COMPLETED.equals(action)) {
            return;
        }
        if (!AssistantStateStore.isConfigured(context) || !AssistantStateStore.isServiceActive(context)) {
            return;
        }
        JarvisAssistantForegroundService.startService(context, JarvisAssistantForegroundService.ACTION_START_SERVICE);
    }
}
