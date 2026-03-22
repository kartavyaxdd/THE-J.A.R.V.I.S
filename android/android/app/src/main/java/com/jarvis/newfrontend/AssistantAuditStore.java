package com.jarvis.newfrontend;

import android.content.Context;
import android.text.TextUtils;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;

import org.json.JSONObject;

import java.io.BufferedWriter;
import java.io.File;
import java.io.FileInputStream;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.Deque;

public final class AssistantAuditStore {
    private static final String AUDIT_FILE_NAME = "assistant_action_audit.jsonl";
    private static final Object FILE_LOCK = new Object();
    private static final long DEDUPE_WINDOW_MS = 2500L;
    private static String lastSignature = "";
    private static long lastTimestampMs = 0L;

    private AssistantAuditStore() {}

    public static void record(Context context, String category, String status, String title, String detail) {
        if (context == null) {
            return;
        }
        try {
            String normalizedCategory = emptyToValue(category, "assistant");
            String normalizedStatus = emptyToValue(status, "info");
            String normalizedTitle = emptyToValue(title, "Assistant event");
            String normalizedDetail = detail == null ? "" : detail;
            long nowMs = System.currentTimeMillis();
            String signature = normalizedCategory + "|" + normalizedStatus + "|" + normalizedTitle + "|" + normalizedDetail;

            synchronized (FILE_LOCK) {
                if (signature.equals(lastSignature) && (nowMs - lastTimestampMs) < DEDUPE_WINDOW_MS) {
                    return;
                }
                lastSignature = signature;
                lastTimestampMs = nowMs;

                JSONObject payload = new JSONObject();
                payload.put("timestamp", Instant.now().toString());
                payload.put("category", normalizedCategory);
                payload.put("status", normalizedStatus);
                payload.put("title", normalizedTitle);
                payload.put("detail", normalizedDetail);

                File auditFile = new File(context.getFilesDir(), AUDIT_FILE_NAME);
                try (BufferedWriter writer = new BufferedWriter(
                    new OutputStreamWriter(
                        new java.io.FileOutputStream(auditFile, true),
                        StandardCharsets.UTF_8
                    )
                )) {
                    writer.write(payload.toString());
                    writer.newLine();
                }
            }
        } catch (Exception ignored) {
        }
    }

    public static JSArray recent(Context context, int limit) {
        JSArray items = new JSArray();
        if (context == null || limit <= 0) {
            return items;
        }

        synchronized (FILE_LOCK) {
            File auditFile = new File(context.getFilesDir(), AUDIT_FILE_NAME);
            if (!auditFile.exists()) {
                return items;
            }

            try (FileInputStream inputStream = new FileInputStream(auditFile)) {
                byte[] bytes = inputStream.readAllBytes();
                String[] lines = new String(bytes, StandardCharsets.UTF_8).split("\\r?\\n");
                Deque<JSObject> recent = new ArrayDeque<>();
                for (String line : lines) {
                    if (TextUtils.isEmpty(line)) {
                        continue;
                    }
                    JSONObject json = new JSONObject(line);
                    JSObject item = new JSObject();
                    item.put("timestamp", json.optString("timestamp", ""));
                    item.put("category", json.optString("category", ""));
                    item.put("status", json.optString("status", ""));
                    item.put("title", json.optString("title", ""));
                    item.put("detail", json.optString("detail", ""));
                    recent.addLast(item);
                    while (recent.size() > limit) {
                        recent.removeFirst();
                    }
                }
                for (JSObject item : recent) {
                    items.put(item);
                }
            } catch (Exception ignored) {
                return new JSArray();
            }
        }
        return items;
    }

    private static String emptyToValue(String value, String fallback) {
        return TextUtils.isEmpty(value) ? fallback : value;
    }
}
