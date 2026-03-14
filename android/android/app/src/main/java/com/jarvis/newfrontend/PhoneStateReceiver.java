package com.jarvis.newfrontend;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.telephony.TelephonyManager;

import com.getcapacitor.JSObject;

public class PhoneStateReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !TelephonyManager.ACTION_PHONE_STATE_CHANGED.equals(intent.getAction())) {
            return;
        }
        if (!PhoneCompanionStateStore.isMonitoringEnabled(context)) {
            return;
        }

        String stateExtra = intent.getStringExtra(TelephonyManager.EXTRA_STATE);
        String incomingNumber = intent.getStringExtra(TelephonyManager.EXTRA_INCOMING_NUMBER);
        String nativeState = mapState(stateExtra);
        if (nativeState.isEmpty()) {
            return;
        }

        JSObject event = PhoneCompanionStateStore.updateCompanionEvent(
            context,
            "cellular",
            nativeState,
            incomingNumber,
            "",
            ""
        );
        if (event == null) {
            return;
        }

        if ("ended".equals(nativeState)) {
            PhoneCompanionPlugin.stopForegroundCompanionService(context);
        } else {
            String status = "ringing".equals(nativeState)
                ? "Incoming phone call detected. Open Jarvis companion."
                : "Real phone call active. Open Jarvis companion.";
            PhoneCompanionPlugin.startForegroundCompanionService(context, "JARVIS Companion", status, "Dismiss");
        }

        PhoneCompanionPlugin.dispatchNativeEvent(event);
    }

    private String mapState(String stateExtra) {
        if (TelephonyManager.EXTRA_STATE_RINGING.equals(stateExtra)) {
            return "ringing";
        }
        if (TelephonyManager.EXTRA_STATE_OFFHOOK.equals(stateExtra)) {
            return "offhook";
        }
        if (TelephonyManager.EXTRA_STATE_IDLE.equals(stateExtra)) {
            return "ended";
        }
        return "";
    }
}
