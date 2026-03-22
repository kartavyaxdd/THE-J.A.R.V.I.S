package com.jarvis.newfrontend;

import android.annotation.TargetApi;
import android.content.ComponentName;
import android.content.Intent;
import android.os.Build;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

@TargetApi(Build.VERSION_CODES.N)
public class JarvisAssistantTileService extends TileService {
    private static long lastRefreshRequestAtMs = 0L;
    private static final long MIN_REFRESH_INTERVAL_MS = 5000L;

    public static void requestRefresh(android.content.Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.N) {
            return;
        }
        long now = System.currentTimeMillis();
        if ((now - lastRefreshRequestAtMs) < MIN_REFRESH_INTERVAL_MS) {
            return;
        }
        lastRefreshRequestAtMs = now;
        try {
            requestListeningState(context, new ComponentName(context, JarvisAssistantTileService.class));
        } catch (Exception ignored) {
        }
    }

    @Override
    public void onStartListening() {
        super.onStartListening();
        updateTile();
    }

    @Override
    public void onClick() {
        super.onClick();
        org.json.JSONObject snapshot = AssistantStateStore.buildSnapshot(this);
        org.json.JSONObject launchReadiness = snapshot.optJSONObject("launchReadiness");
        Intent intent = new Intent(this, JarvisAssistantForegroundService.class);
        String preferredEntryAction = launchReadiness != null
            ? launchReadiness.optString("preferredEntryAction", "open_settings")
            : "open_settings";
        if ("show_overlay".equals(preferredEntryAction)) {
            intent.setAction(JarvisAssistantForegroundService.ACTION_SHOW_OVERLAY);
            startForegroundService(intent);
            updateTile();
            return;
        }

        Intent launchIntent;
        switch (preferredEntryAction) {
            case "start_voice":
                launchIntent = AssistantActionBroker.buildLaunchIntent(this, "/voice", "tile_talk", "", "");
                break;
            case "open_pending_confirmation":
                org.json.JSONObject pendingConfirmation = snapshot.optJSONObject("pendingConfirmation");
                String routeHint = pendingConfirmation != null
                    ? pendingConfirmation.optString("routeHint", "/settings")
                    : "/settings";
                launchIntent = AssistantActionBroker.buildLaunchIntent(this, routeHint, "tile_pending_confirmation", "", "");
                break;
            case "open_settings":
            default:
                launchIntent = AssistantActionBroker.buildLaunchIntent(this, "/settings", "tile_setup", "", "");
                break;
        }
        try {
            startActivityAndCollapse(launchIntent);
        } catch (Exception launchError) {
            intent.setAction(JarvisAssistantForegroundService.ACTION_FIX_SETUP);
            startForegroundService(intent);
        }
        updateTile();
    }

    private void updateTile() {
        Tile tile = getQsTile();
        if (tile == null) {
            return;
        }
        org.json.JSONObject snapshot = AssistantStateStore.buildSnapshot(this);
        String state = snapshot.optString("state", "idle");
        org.json.JSONObject launchReadiness = snapshot.optJSONObject("launchReadiness");
        String readinessSummary = launchReadiness != null
            ? launchReadiness.optString("summary", "Tap to summon")
            : "Tap to summon";
        tile.setLabel("JARVIS");
        String subtitle;
        switch (state) {
            case "connecting":
                subtitle = "Connecting";
                break;
            case "wake":
                subtitle = "Wake word";
                break;
            case "listening":
                subtitle = "Listening";
                break;
            case "processing":
            case "thinking_fast":
                subtitle = "Thinking";
                break;
            case "speaking":
                subtitle = "Speaking";
                break;
            case "interrupted":
                subtitle = "Interrupted";
                break;
            case "armed":
                subtitle = readinessSummary;
                break;
            default:
                subtitle = AssistantStateStore.isOverlayVisible(this) ? "Overlay active" : readinessSummary;
                break;
        }
        tile.setSubtitle(subtitle);
        tile.setState(
            "connecting".equals(state)
                || "wake".equals(state)
                || "listening".equals(state)
                || "processing".equals(state)
                || "thinking_fast".equals(state)
                || "speaking".equals(state)
                ? Tile.STATE_ACTIVE
                : Tile.STATE_INACTIVE
        );
        tile.updateTile();
    }
}
