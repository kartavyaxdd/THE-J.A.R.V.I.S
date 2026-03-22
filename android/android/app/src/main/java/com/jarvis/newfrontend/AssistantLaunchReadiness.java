package com.jarvis.newfrontend;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

public final class AssistantLaunchReadiness {
    public static final class Result {
        public final String summary;
        public final boolean quickStartAvailable;
        public final boolean everywhereReady;
        public final String preferredEntryAction;
        public final String experienceLevel;
        public final String entrySurfaceLabel;
        public final List<String> hardBlockers;
        public final List<String> softBlockers;
        public final List<String> blockers;

        private Result(
            String summary,
            boolean quickStartAvailable,
            boolean everywhereReady,
            String preferredEntryAction,
            String experienceLevel,
            String entrySurfaceLabel,
            List<String> hardBlockers,
            List<String> softBlockers,
            List<String> blockers
        ) {
            this.summary = summary;
            this.quickStartAvailable = quickStartAvailable;
            this.everywhereReady = everywhereReady;
            this.preferredEntryAction = preferredEntryAction;
            this.experienceLevel = experienceLevel;
            this.entrySurfaceLabel = entrySurfaceLabel;
            this.hardBlockers = hardBlockers;
            this.softBlockers = softBlockers;
            this.blockers = blockers;
        }
    }

    private AssistantLaunchReadiness() {}

    public static Result build(
        boolean configured,
        boolean hasMicrophonePermission,
        boolean hasNotificationPermission,
        boolean canShowOverlay,
        boolean ignoresBatteryOptimizations,
        boolean supportsDefaultAssistEntry,
        boolean hasPendingConfirmation
    ) {
        List<String> hardBlockers = new ArrayList<>();
        List<String> softBlockers = new ArrayList<>();

        if (!configured) {
            hardBlockers.add("backend");
        }
        if (!hasMicrophonePermission) {
            hardBlockers.add("microphone");
        }
        if (!hasNotificationPermission) {
            hardBlockers.add("notifications");
        }
        if (!canShowOverlay) {
            softBlockers.add("overlay");
        }
        if (!ignoresBatteryOptimizations) {
            softBlockers.add("battery");
        }
        if (!supportsDefaultAssistEntry) {
            softBlockers.add("default_assistant");
        }

        boolean quickStartAvailable = hardBlockers.isEmpty();
        boolean everywhereReady = quickStartAvailable && softBlockers.isEmpty();

        String preferredEntryAction;
        if (!quickStartAvailable) {
            preferredEntryAction = "open_settings";
        } else if (canShowOverlay) {
            preferredEntryAction = "show_overlay";
        } else {
            preferredEntryAction = "start_voice";
        }

        String experienceLevel;
        String entrySurfaceLabel;
        if (!quickStartAvailable) {
            experienceLevel = "setup_required";
            entrySurfaceLabel = "Complete setup";
        } else if (everywhereReady) {
            experienceLevel = "everywhere_ready";
            entrySurfaceLabel = "Overlay summon";
        } else if (supportsDefaultAssistEntry) {
            experienceLevel = "voice_ready";
            entrySurfaceLabel = "Default assist voice";
        } else {
            experienceLevel = "voice_ready";
            entrySurfaceLabel = "Manual voice summon";
        }

        List<String> allBlockers = new ArrayList<>(hardBlockers.size() + softBlockers.size());
        allBlockers.addAll(hardBlockers);
        allBlockers.addAll(softBlockers);

        return new Result(
            buildSummary(quickStartAvailable, everywhereReady, hardBlockers, softBlockers, hasPendingConfirmation),
            quickStartAvailable,
            everywhereReady,
            preferredEntryAction,
            experienceLevel,
            entrySurfaceLabel,
            new ArrayList<>(hardBlockers),
            new ArrayList<>(softBlockers),
            allBlockers
        );
    }

    public static JSONObject toJson(Result result) {
        try {
            JSONObject payload = new JSONObject();
            payload.put("summary", result.summary);
            payload.put("quickStartAvailable", result.quickStartAvailable);
            payload.put("everywhereReady", result.everywhereReady);
            payload.put("preferredEntryAction", result.preferredEntryAction);
            payload.put("experienceLevel", result.experienceLevel);
            payload.put("entrySurfaceLabel", result.entrySurfaceLabel);
            payload.put("hardBlockers", toJsonArray(result.hardBlockers));
            payload.put("softBlockers", toJsonArray(result.softBlockers));
            payload.put("blockers", toJsonArray(result.blockers));
            payload.put("setupSteps", toJsonArray(result.blockers));
            return payload;
        } catch (Exception ignored) {
            return new JSONObject();
        }
    }

    private static String buildSummary(
        boolean quickStartAvailable,
        boolean everywhereReady,
        List<String> hardBlockers,
        List<String> softBlockers,
        boolean hasPendingConfirmation
    ) {
        if (everywhereReady) {
            return "Ready from anywhere on your phone";
        }
        if (!quickStartAvailable) {
            return "Needs " + joinDisplayNames(hardBlockers);
        }
        if (softBlockers.size() == 1 && softBlockers.contains("overlay")) {
            return "Talk ready, overlay blocked";
        }
        if (softBlockers.size() == 1 && softBlockers.contains("default_assistant")) {
            return "Talk ready, default assistant not set";
        }
        if (softBlockers.isEmpty()) {
            return "Talk ready";
        }
        return "Talk ready, improve " + joinDisplayNames(softBlockers);
    }

    private static JSONArray toJsonArray(List<String> items) {
        JSONArray array = new JSONArray();
        appendAll(array, items);
        return array;
    }

    private static void appendAll(JSONArray array, List<String> items) {
        for (String item : items) {
            array.put(item);
        }
    }

    private static String joinDisplayNames(List<String> items) {
        List<String> labels = new ArrayList<>();
        for (String item : items) {
            labels.add(displayName(item));
        }
        StringBuilder builder = new StringBuilder();
        for (int index = 0; index < labels.size(); index += 1) {
            if (index > 0) {
                builder.append(", ");
            }
            builder.append(labels.get(index));
        }
        return builder.toString();
    }

    private static String displayName(String item) {
        switch (item) {
            case "backend":
                return "backend";
            case "microphone":
                return "microphone";
            case "notifications":
                return "notifications";
            case "overlay":
                return "overlay";
            case "battery":
                return "battery";
            case "default_assistant":
                return "default assistant";
            default:
                return item;
        }
    }
}
