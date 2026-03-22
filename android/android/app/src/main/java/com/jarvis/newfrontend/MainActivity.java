package com.jarvis.newfrontend;

import android.content.Intent;
import android.content.ClipData;
import android.net.Uri;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.TextUtils;
import android.webkit.WebSettings;

import com.getcapacitor.BridgeActivity;
import com.getcapacitor.JSObject;

import java.util.ArrayList;
import java.util.List;

public class MainActivity extends BridgeActivity {
    private static String lastHandledIntentSignature = "";
    private static long lastHandledIntentAtMs = 0L;
    private static final long DUPLICATE_INTENT_WINDOW_MS = 1500L;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(PhoneCompanionPlugin.class);
        registerPlugin(AssistantPlugin.class);
        super.onCreate(savedInstanceState);
        handleAssistantIntent(getIntent());

        if (getBridge() == null || getBridge().getWebView() == null) {
            return;
        }

        WebSettings settings = getBridge().getWebView().getSettings();
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleAssistantIntent(intent);
    }

    private void handleAssistantIntent(Intent intent) {
        if (intent == null) {
            return;
        }
        if (isDuplicateAssistantIntent(intent)) {
            return;
        }
        if (Intent.ACTION_ASSIST.equals(intent.getAction())) {
            AssistantStateStore.setPendingLaunchContext(this, "/voice", "assist_entry", "");
            primeAssistantEntry(true, true);
            AssistantAuditStore.record(this, "entry", "success", "System assist invoked", "Android launched Jarvis through ACTION_ASSIST.");
            JSObject launchContext = AssistantStateStore.peekPendingLaunchContext(this);
            if (launchContext != null) {
                AssistantPlugin.notifyLaunchContext(launchContext);
            }
            return;
        }
        if (Intent.ACTION_VOICE_COMMAND.equals(intent.getAction())) {
            AssistantStateStore.setPendingLaunchContext(this, "/voice", "voice_command_entry", "");
            primeAssistantEntry(true, true);
            AssistantAuditStore.record(this, "entry", "success", "Voice command invoked", "Android launched Jarvis through ACTION_VOICE_COMMAND.");
            JSObject launchContext = AssistantStateStore.peekPendingLaunchContext(this);
            if (launchContext != null) {
                AssistantPlugin.notifyLaunchContext(launchContext);
            }
            return;
        }
        if (Intent.ACTION_VIEW.equals(intent.getAction()) && intent.getData() != null) {
            android.net.Uri data = intent.getData();
            if ("jarvisnewfrontend".equals(data.getScheme()) && "assistant".equals(data.getHost())) {
                String route = data.getPath();
                String reason = data.getQueryParameter("reason");
                String sharedText = data.getQueryParameter("shared");
                String assistantAction = data.getQueryParameter("assistantAction");
                AssistantStateStore.setPendingLaunchContext(this, route, reason, sharedText, assistantAction);
                primeAssistantEntry("/voice".equals(route) && TextUtils.isEmpty(assistantAction), true);
                AssistantAuditStore.record(this, "entry", "success", "Assistant deep link opened", "Route " + route + " was opened from assistant context.");
                JSObject launchContext = AssistantStateStore.peekPendingLaunchContext(this);
                if (launchContext != null) {
                    AssistantPlugin.notifyLaunchContext(launchContext);
                }
                return;
            }
        }
        if (Intent.ACTION_SEND.equals(intent.getAction()) || Intent.ACTION_SEND_MULTIPLE.equals(intent.getAction())) {
            String sharedText = extractSharedText(intent);
            AssistantStateStore.setPendingLaunchContext(this, "/chat", "share_target", sharedText);
            primeAssistantEntry(false, true);
            AssistantAuditStore.record(this, "entry", "success", "Share target opened", "Incoming shared text was routed into Jarvis chat.");
            JSObject launchContext = AssistantStateStore.peekPendingLaunchContext(this);
            if (launchContext != null) {
                AssistantPlugin.notifyLaunchContext(launchContext);
            }
            return;
        }
        if (Intent.ACTION_PROCESS_TEXT.equals(intent.getAction())) {
            CharSequence processText = intent.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT);
            String sharedText = processText == null ? extractSharedText(intent) : processText.toString();
            AssistantStateStore.setPendingLaunchContext(this, "/chat", "process_text", sharedText);
            primeAssistantEntry(false, true);
            AssistantAuditStore.record(this, "entry", "success", "Process text invoked", "Selected text was routed into Jarvis chat.");
            JSObject launchContext = AssistantStateStore.peekPendingLaunchContext(this);
            if (launchContext != null) {
                AssistantPlugin.notifyLaunchContext(launchContext);
            }
        }
    }

    private void primeAssistantEntry(boolean startVoice, boolean warmAssistant) {
        AssistantRuntimeManager runtimeManager = AssistantRuntimeManager.getInstance(this);
        if (warmAssistant || startVoice) {
            runtimeManager.startAssistant();
        }
        if (startVoice) {
            runtimeManager.startVoiceSession();
        }
        if (warmAssistant || startVoice) {
            JarvisAssistantForegroundService.startService(this, JarvisAssistantForegroundService.ACTION_START_SERVICE);
        }
    }

    private boolean isDuplicateAssistantIntent(Intent intent) {
        StringBuilder signatureBuilder = new StringBuilder();
        signatureBuilder.append(intent.getAction() == null ? "" : intent.getAction());
        signatureBuilder.append("|");
        signatureBuilder.append(intent.getDataString() == null ? "" : intent.getDataString());
        signatureBuilder.append("|");
        signatureBuilder.append(intent.getType() == null ? "" : intent.getType());
        signatureBuilder.append("|");
        signatureBuilder.append(extractSharedText(intent));
        signatureBuilder.append("|");
        signatureBuilder.append(intent.getStringExtra(Intent.EXTRA_SUBJECT) == null ? "" : intent.getStringExtra(Intent.EXTRA_SUBJECT));
        signatureBuilder.append("|");
        signatureBuilder.append(intent.getClipData() == null ? 0 : intent.getClipData().getItemCount());
        CharSequence processText = intent.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT);
        signatureBuilder.append("|");
        signatureBuilder.append(processText == null ? "" : processText.toString());

        String signature = signatureBuilder.toString();
        long now = SystemClock.elapsedRealtime();
        boolean isDuplicate = signature.equals(lastHandledIntentSignature) && (now - lastHandledIntentAtMs) < DUPLICATE_INTENT_WINDOW_MS;
        if (!isDuplicate) {
            lastHandledIntentSignature = signature;
            lastHandledIntentAtMs = now;
        }
        return isDuplicate;
    }

    private String extractSharedText(Intent intent) {
        List<String> parts = new ArrayList<>();
        appendSharePart(parts, intent.getStringExtra(Intent.EXTRA_SUBJECT));

        CharSequence extraText = intent.getCharSequenceExtra(Intent.EXTRA_TEXT);
        if (extraText != null) {
            appendSharePart(parts, extraText.toString());
        }

        ArrayList<String> extraTextList = intent.getStringArrayListExtra(Intent.EXTRA_TEXT);
        if (extraTextList != null) {
            for (String item : extraTextList) {
                appendSharePart(parts, item);
            }
        }

        ClipData clipData = intent.getClipData();
        if (clipData != null) {
            for (int index = 0; index < clipData.getItemCount(); index += 1) {
                ClipData.Item item = clipData.getItemAt(index);
                if (item == null) {
                    continue;
                }
                CharSequence text = item.getText();
                if (text != null) {
                    appendSharePart(parts, text.toString());
                }
                Uri uri = item.getUri();
                if (uri != null) {
                    appendSharePart(parts, uri.toString());
                }
            }
        }

        appendSharePart(parts, intent.getDataString());
        return String.join("\n\n", parts);
    }

    private void appendSharePart(List<String> parts, String value) {
        if (TextUtils.isEmpty(value)) {
            return;
        }
        String normalized = value.trim();
        if (normalized.isEmpty()) {
            return;
        }
        if (!parts.contains(normalized)) {
            parts.add(normalized);
        }
    }
}
