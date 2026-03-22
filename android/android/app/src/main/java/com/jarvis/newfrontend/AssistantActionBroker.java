package com.jarvis.newfrontend;

import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.text.TextUtils;

import com.getcapacitor.JSObject;

import org.json.JSONArray;

public final class AssistantActionBroker {
    private AssistantActionBroker() {}

    public static JSObject buildCapabilityMatrix(Context context) {
        JSObject payload = new JSObject();
        payload.put("safeActions", new JSONArray()
            .put("open_chat")
            .put("open_voice")
            .put("open_browser")
            .put("open_desktop")
            .put("open_memory")
            .put("open_settings")
            .put("show_overlay")
            .put("hide_overlay")
            .put("start_voice")
            .put("interrupt_voice")
            .put("stop_voice")
            .put("stop_assistant"));
        payload.put("confirmRequiredActions", new JSONArray()
            .put("desktop_unlock")
            .put("send_message")
            .put("place_call")
            .put("post_content"));
        payload.put("unsupportedActions", new JSONArray()
            .put("background_hotword")
            .put("call_audio_capture")
            .put("cross_app_accessibility_control"));
        payload.put("capabilities", AssistantStateStore.buildCapabilities(context));
        return payload;
    }

    public static JSObject execute(Context context, String action, JSObject payload) {
        String normalized = action == null ? "" : action.trim().toLowerCase();
        JSObject result = new JSObject();
        result.put("action", normalized);

        switch (normalized) {
            case "open_chat":
                launchRoute(context, "/chat", "assistant_action", payload != null ? payload.getString("sharedText", "") : "");
                AssistantAuditStore.record(context, "action", "success", "Opened chat", "Jarvis opened the chat surface.");
                result.put("status", "ok");
                return result;
            case "open_voice":
                AssistantRuntimeManager.getInstance(context).summonAssistant("voice");
                AssistantAuditStore.record(context, "action", "success", "Opened voice", "Jarvis opened the native voice surface.");
                result.put("status", "ok");
                return result;
            case "open_browser":
                launchRoute(context, "/browser", "assistant_action", "");
                AssistantAuditStore.record(context, "action", "success", "Opened browser", "Jarvis opened the browser surface.");
                result.put("status", "ok");
                return result;
            case "open_desktop":
                launchRoute(context, "/desktop", "assistant_action", "");
                AssistantAuditStore.record(context, "action", "success", "Opened desktop", "Jarvis opened the desktop surface.");
                result.put("status", "ok");
                return result;
            case "open_memory":
                launchRoute(context, "/memory", "assistant_action", "");
                AssistantAuditStore.record(context, "action", "success", "Opened memory", "Jarvis opened the memory surface.");
                result.put("status", "ok");
                return result;
            case "open_settings":
                launchRoute(context, "/settings", "assistant_action", "");
                AssistantAuditStore.record(context, "action", "success", "Opened settings", "Jarvis opened assistant settings.");
                result.put("status", "ok");
                return result;
            case "show_overlay":
                if (!AssistantStateStore.buildCapabilities(context).optBoolean("canShowOverlay", false)) {
                    AssistantAuditStore.record(context, "action", "blocked", "Overlay summon blocked", "Overlay permission is still missing.");
                    result.put("status", "blocked");
                    result.put("error", "Overlay permission is required before Jarvis can float above other apps.");
                    return result;
                }
                AssistantOverlayService.showOverlay(context);
                AssistantAuditStore.record(context, "action", "success", "Overlay shown", "Jarvis showed the overlay surface.");
                result.put("status", "ok");
                return result;
            case "hide_overlay":
                AssistantOverlayService.hideOverlay(context);
                AssistantAuditStore.record(context, "action", "success", "Overlay hidden", "Jarvis dismissed the overlay surface.");
                result.put("status", "ok");
                return result;
            case "start_voice":
                AssistantRuntimeManager.getInstance(context).summonAssistant("voice");
                AssistantAuditStore.record(context, "action", "success", "Voice session requested", "Jarvis was summoned into native voice mode.");
                result.put("status", "ok");
                return result;
            case "interrupt_voice":
                AssistantRuntimeManager.getInstance(context).interruptVoice();
                AssistantAuditStore.record(context, "action", "success", "Voice interrupted", "Jarvis interrupted the current voice reply.");
                result.put("status", "ok");
                return result;
            case "stop_voice":
                AssistantRuntimeManager.getInstance(context).stopVoiceSession();
                AssistantAuditStore.record(context, "action", "success", "Voice stopped", "Jarvis ended the active voice session.");
                result.put("status", "ok");
                return result;
            case "stop_assistant":
                AssistantRuntimeManager.getInstance(context).stopAssistant();
                JarvisAssistantForegroundService.startService(context, JarvisAssistantForegroundService.ACTION_STOP_SERVICE);
                AssistantAuditStore.record(context, "action", "success", "Assistant stopped", "Jarvis background assistant service was stopped.");
                result.put("status", "ok");
                return result;
            case "desktop_unlock":
            case "send_message":
            case "place_call":
            case "post_content":
                stageConfirmation(context, normalized);
                AssistantAuditStore.record(context, "action", "confirmation_required", "Confirmation required", "Jarvis staged a risky action for approval: " + normalized + ".");
                result.put("status", "confirmation_required");
                result.put("error", "This action needs explicit confirmation before Jarvis can continue.");
                return result;
            default:
                AssistantAuditStore.record(context, "action", "unsupported", "Unsupported action", "Jarvis cannot execute unsupported assistant action: " + normalized + ".");
                result.put("status", "unsupported");
                result.put("error", "Action is not supported on this device/runtime.");
                return result;
        }
    }

    public static JSObject confirmPending(Context context) {
        JSObject result = new JSObject();
        JSObject pending = pendingConfirmation(context);
        if (pending == null) {
            result.put("status", "idle");
            return result;
        }

        String action = pending.getString("action", "");
        String routeHint = pending.getString("routeHint", "");
        AssistantStateStore.clearPendingConfirmation(context);
        AssistantAuditStore.record(context, "action", "confirmed", "Pending action confirmed", "Confirmed assistant action: " + action + ".");

        if ("desktop_unlock".equals(action) && !TextUtils.isEmpty(routeHint)) {
            launchRoute(context, routeHint, "assistant_confirmation", "");
            result.put("status", "confirmed");
            result.put("action", action);
            result.put("next", routeHint);
            return result;
        }

        if ("send_message".equals(action) || "post_content".equals(action)) {
            launchRoute(context, "/chat", "assistant_confirmation", "");
            result.put("status", "confirmed_manual_followup");
            result.put("action", action);
            result.put("next", "/chat");
            return result;
        }

        if ("place_call".equals(action)) {
            launchRoute(context, "/voice", "assistant_confirmation", "");
            result.put("status", "confirmed_manual_followup");
            result.put("action", action);
            result.put("next", "/voice");
            return result;
        }

        result.put("status", "confirmed");
        result.put("action", action);
        return result;
    }

    public static JSObject rejectPending(Context context) {
        JSObject result = new JSObject();
        JSObject pending = pendingConfirmation(context);
        AssistantStateStore.clearPendingConfirmation(context);
        AssistantAuditStore.record(
            context,
            "action",
            "dismissed",
            "Pending action dismissed",
            "Dismissed assistant action: " + (pending != null ? pending.getString("action", "") : "") + "."
        );
        result.put("status", "dismissed");
        result.put("action", pending != null ? pending.getString("action", "") : "");
        return result;
    }

    private static void stageConfirmation(Context context, String action) {
        switch (action) {
            case "desktop_unlock":
                AssistantStateStore.setPendingConfirmation(
                    context,
                    action,
                    "Unlock desktop controls?",
                    "Jarvis wants to open trusted desktop control. Confirm before privileged control is exposed.",
                    "/desktop"
                );
                break;
            case "send_message":
                AssistantStateStore.setPendingConfirmation(
                    context,
                    action,
                    "Send a message?",
                    "Jarvis wants to send a message. Review and confirm before anything leaves your phone.",
                    "/chat"
                );
                break;
            case "place_call":
                AssistantStateStore.setPendingConfirmation(
                    context,
                    action,
                    "Place a call?",
                    "Jarvis wants to start a phone action. Confirm first so no call is placed unexpectedly.",
                    "/voice"
                );
                break;
            case "post_content":
                AssistantStateStore.setPendingConfirmation(
                    context,
                    action,
                    "Publish content?",
                    "Jarvis wants to post content. Confirm before anything is shared externally.",
                    "/chat"
                );
                break;
            default:
                break;
        }
    }

    private static JSObject pendingConfirmation(Context context) {
        try {
            Object pending = AssistantStateStore.buildSnapshot(context).get("pendingConfirmation");
            if (pending instanceof JSObject) {
                return (JSObject) pending;
            }
            if (pending instanceof org.json.JSONObject) {
                org.json.JSONObject json = (org.json.JSONObject) pending;
                JSObject payload = new JSObject();
                payload.put("action", json.optString("action", ""));
                payload.put("title", json.optString("title", ""));
                payload.put("description", json.optString("description", ""));
                payload.put("routeHint", json.optString("routeHint", ""));
                payload.put("createdAt", json.optString("createdAt", ""));
                return payload;
            }
        } catch (Exception ignored) {
        }
        return null;
    }

    static void launchRoute(Context context, String route, String reason, String sharedText) {
        launchRoute(context, route, reason, sharedText, "");
    }

    static void launchRoute(Context context, String route, String reason, String sharedText, String assistantAction) {
        Intent intent = buildLaunchIntent(context, route, reason, sharedText, assistantAction);
        context.startActivity(intent);
    }

    static Intent buildLaunchIntent(Context context, String route, String reason, String sharedText) {
        return buildLaunchIntent(context, route, reason, sharedText, "");
    }

    static Intent buildLaunchIntent(Context context, String route, String reason, String sharedText, String assistantAction) {
        StringBuilder deepLink = new StringBuilder("jarvisnewfrontend://assistant");
        if (!TextUtils.isEmpty(route)) {
            if (!route.startsWith("/")) {
                deepLink.append("/");
            }
            deepLink.append(route);
        }
        boolean hasQuery = false;
        if (!TextUtils.isEmpty(reason)) {
            deepLink.append("?reason=").append(Uri.encode(reason));
            hasQuery = true;
        }
        if (!TextUtils.isEmpty(sharedText)) {
            deepLink.append(hasQuery ? "&" : "?");
            deepLink.append("shared=").append(Uri.encode(sharedText));
            hasQuery = true;
        }
        if (!TextUtils.isEmpty(assistantAction)) {
            deepLink.append(hasQuery ? "&" : "?");
            deepLink.append("assistantAction=").append(Uri.encode(assistantAction));
        }

        Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(deepLink.toString()));
        intent.setPackage(context.getPackageName());
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        return intent;
    }
}
