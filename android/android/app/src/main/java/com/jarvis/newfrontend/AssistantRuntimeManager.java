package com.jarvis.newfrontend;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioFocusRequest;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.media.MediaPlayer;
import android.media.MediaRecorder;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
import android.text.TextUtils;
import android.util.Base64;

import androidx.core.content.ContextCompat;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;

public final class AssistantRuntimeManager {
    private static final int SAMPLE_RATE = 16000;
    private static final int FRAME_SAMPLES = 1024;
    private static final double INTERRUPT_THRESHOLD = 0.04d;
    private static final long INTERRUPT_COOLDOWN_MS = 600L;

    private static AssistantRuntimeManager instance;

    private final Context appContext;
    private final ExecutorService networkExecutor = Executors.newSingleThreadExecutor();
    private final OkHttpClient okHttpClient = new OkHttpClient.Builder()
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .build();
    private final Object playbackLock = new Object();

    private WebSocket webSocket;
    private AudioRecord audioRecord;
    private Thread captureThread;
    private boolean captureRunning = false;
    private boolean voiceActive = false;
    private boolean voiceConnecting = false;
    private long lastInterruptAt = 0L;
    private String lastHapticCue = "";
    private long lastHapticCueAt = 0L;

    private final Deque<File> playbackQueue = new ArrayDeque<>();
    private MediaPlayer mediaPlayer;

    private final AudioManager audioManager;
    private final ConnectivityManager connectivityManager;
    private AudioFocusRequest audioFocusRequest;
    private final AudioManager.OnAudioFocusChangeListener audioFocusChangeListener = this::handleAudioFocusChange;
    private final AudioDeviceCallback audioDeviceCallback = new AudioDeviceCallback() {
        @Override
        public void onAudioDevicesAdded(AudioDeviceInfo[] addedDevices) {
            updateAudioRoute();
            AssistantPlugin.notifyAssistantState();
            JarvisAssistantForegroundService.requestRefresh(appContext);
        }

        @Override
        public void onAudioDevicesRemoved(AudioDeviceInfo[] removedDevices) {
            updateAudioRoute();
            AssistantPlugin.notifyAssistantState();
            JarvisAssistantForegroundService.requestRefresh(appContext);
        }
    };
    private final ConnectivityManager.NetworkCallback networkCallback = new ConnectivityManager.NetworkCallback() {
        @Override
        public void onAvailable(Network network) {
            handleNetworkAvailabilityChange(isNetworkAvailable());
        }

        @Override
        public void onLost(Network network) {
            handleNetworkAvailabilityChange(isNetworkAvailable());
        }
    };

    private AssistantRuntimeManager(Context context) {
        this.appContext = context.getApplicationContext();
        this.audioManager = (AudioManager) appContext.getSystemService(Context.AUDIO_SERVICE);
        this.connectivityManager = (ConnectivityManager) appContext.getSystemService(Context.CONNECTIVITY_SERVICE);
        if (this.audioManager != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            try {
                this.audioManager.registerAudioDeviceCallback(audioDeviceCallback, null);
            } catch (Exception ignored) {
            }
        }
        AssistantStateStore.setNetworkAvailable(appContext, isNetworkAvailable());
        if (this.connectivityManager != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
            try {
                this.connectivityManager.registerDefaultNetworkCallback(networkCallback);
            } catch (Exception ignored) {
            }
        }
    }

    public static synchronized AssistantRuntimeManager getInstance(Context context) {
        if (instance == null) {
            instance = new AssistantRuntimeManager(context);
        }
        return instance;
    }

    public synchronized void startAssistant() {
        boolean wasActive = AssistantStateStore.isServiceActive(appContext);
        AssistantStateStore.setServiceActive(appContext, true);
        if (!voiceActive && !voiceConnecting && webSocket == null) {
            AssistantStateStore.updateRuntimeState(appContext, "armed", "armed", false);
        }
        AssistantStateStore.clearLastError(appContext);
        if (!wasActive) {
            AssistantAuditStore.record(appContext, "runtime", "success", "Assistant armed", "Native runtime is now armed and ready.");
        }
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(appContext);
    }

    public synchronized void stopAssistant() {
        boolean wasActive = AssistantStateStore.isServiceActive(appContext);
        stopVoiceSessionInternal(true);
        AssistantOverlayService.hideOverlay(appContext);
        AssistantStateStore.setServiceActive(appContext, false);
        AssistantStateStore.clearConversationState(appContext, false);
        if (wasActive) {
            AssistantAuditStore.record(appContext, "runtime", "success", "Assistant stopped", "Native runtime was stopped.");
        }
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(appContext);
    }

    public synchronized void summonAssistant(String mode) {
        startAssistant();
        org.json.JSONObject launchReadiness = AssistantStateStore.buildSnapshot(appContext).optJSONObject("launchReadiness");
        boolean quickStartAvailable = launchReadiness != null && launchReadiness.optBoolean("quickStartAvailable", false);
        if ("overlay".equalsIgnoreCase(mode)) {
            if (launchReadiness != null && !"show_overlay".equals(launchReadiness.optString("preferredEntryAction", "show_overlay"))) {
                AssistantActionBroker.launchRoute(appContext, "/settings", "assistant_overlay_blocked", "");
                return;
            }
            AssistantOverlayService.showOverlay(appContext);
            return;
        }
        if ("voice".equalsIgnoreCase(mode) || TextUtils.isEmpty(mode)) {
            if (!quickStartAvailable) {
                AssistantActionBroker.launchRoute(appContext, "/settings", "assistant_voice_setup", "");
                return;
            }
            startVoiceSession();
            AssistantActionBroker.launchRoute(appContext, "/voice", "assistant_summon", "");
            return;
        }
        AssistantActionBroker.launchRoute(appContext, "/" + mode.toLowerCase(), "assistant_summon", "");
    }

    public synchronized void startVoiceSession() {
        if (voiceActive || voiceConnecting || webSocket != null) {
            AssistantPlugin.notifyAssistantState();
            JarvisAssistantForegroundService.requestRefresh(appContext);
            return;
        }
        if (!AssistantStateStore.isConfigured(appContext)) {
            setError("Configure the Jarvis backend URL before starting assistant voice.");
            return;
        }
        if (!isNetworkAvailable()) {
            setError("Network unavailable. Connect to Wi-Fi or mobile data before starting assistant voice.");
            return;
        }
        startAssistant();
        AssistantStateStore.clearConversationState(appContext, true);
        AssistantStateStore.updateRuntimeState(appContext, "connecting", "connecting", false);
        voiceConnecting = true;
        AssistantAuditStore.record(appContext, "voice", "pending", "Voice session requested", "Jarvis is connecting a native voice session.");
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(appContext);
        networkExecutor.execute(this::connectVoiceSession);
    }

    public synchronized void stopVoiceSession() {
        stopVoiceSessionInternal(false);
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(appContext);
    }

    public synchronized void interruptVoice() {
        stopCurrentPlayback();
        clearPlaybackQueue();
        sendWebSocketEvent(jsonWithType("interrupt"));
        AssistantStateStore.updateRuntimeState(appContext, "interrupted", "active", true);
        AssistantAuditStore.record(appContext, "voice", "success", "Voice interrupted", "Jarvis interrupted playback and returned to listening.");
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(appContext);
    }

    public synchronized void setMuted(boolean muted) {
        AssistantStateStore.setMuted(appContext, muted);
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(appContext);
    }

    private void connectVoiceSession() {
        String sessionId = "";
        try {
            JSONObject session = createAndroidCallSession();
            sessionId = session.optString("session_id", "");
            AssistantStateStore.updateSession(appContext, sessionId, session.optString("status", "connecting"), false);
            String socketUrl = buildWebSocketUrl(AssistantStateStore.getApiBaseUrl(appContext), sessionId);
            Request request = new Request.Builder().url(socketUrl).build();
            synchronized (this) {
                webSocket = okHttpClient.newWebSocket(request, new AssistantSocketListener());
            }
        } catch (Exception error) {
            voiceConnecting = false;
            setError("Could not start assistant voice: " + error.getMessage());
            if (!TextUtils.isEmpty(sessionId)) {
                hangupSession(sessionId);
            }
        }
    }

    private JSONObject createAndroidCallSession() throws Exception {
        URL url = new URL(AssistantStateStore.getApiBaseUrl(appContext) + "/android/calls/session");
        HttpURLConnection connection = (HttpURLConnection) url.openConnection();
        connection.setRequestMethod("POST");
        connection.setRequestProperty("Content-Type", "application/json");
        connection.setRequestProperty("Accept", "application/json");
        connection.setDoOutput(true);
        connection.setConnectTimeout(8000);
        connection.setReadTimeout(10000);

        JSONObject payload = new JSONObject();
        payload.put("device_id", AssistantStateStore.getDeviceId(appContext));
        payload.put("device_name", AssistantStateStore.getDeviceName(appContext));
        payload.put("question", "");

        try (java.io.OutputStream outputStream = connection.getOutputStream()) {
            byte[] body = payload.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
            outputStream.write(body);
        }

        int code = connection.getResponseCode();
        BufferedReader reader = new BufferedReader(new InputStreamReader(
            code >= 200 && code < 300 ? connection.getInputStream() : connection.getErrorStream()
        ));
        StringBuilder response = new StringBuilder();
        String line;
        while ((line = reader.readLine()) != null) {
            response.append(line);
        }
        connection.disconnect();
        if (code < 200 || code >= 300) {
            throw new IllegalStateException(response.toString());
        }
        return new JSONObject(response.toString());
    }

    private void hangupSession(String sessionId) {
        if (TextUtils.isEmpty(sessionId) || !AssistantStateStore.isConfigured(appContext)) {
            return;
        }
        networkExecutor.execute(() -> {
            try {
                URL url = new URL(AssistantStateStore.getApiBaseUrl(appContext) + "/android/calls/" + sessionId + "/hangup");
                HttpURLConnection connection = (HttpURLConnection) url.openConnection();
                connection.setRequestMethod("POST");
                connection.setRequestProperty("Content-Type", "application/json");
                connection.setDoOutput(true);
                connection.getOutputStream().write("{}".getBytes(java.nio.charset.StandardCharsets.UTF_8));
                connection.getResponseCode();
                connection.disconnect();
            } catch (Exception ignored) {
            }
        });
    }

    private synchronized void beginAudioCapture() {
        if (captureRunning) {
            return;
        }
        if (!hasMicPermission()) {
            setError("Microphone permission is required for voice mode.");
            return;
        }
        requestAudioFocus();
        int minBufferSize = AudioRecord.getMinBufferSize(
            SAMPLE_RATE,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT
        );
        int bufferSize = Math.max(minBufferSize, FRAME_SAMPLES * 4);
        audioRecord = new AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION,
            SAMPLE_RATE,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            bufferSize
        );
        audioRecord.startRecording();
        captureRunning = true;
        voiceActive = true;
        voiceConnecting = false;
        updateAudioRoute();
        performHapticCue("listening");

        captureThread = new Thread(() -> {
            short[] shortBuffer = new short[FRAME_SAMPLES];
            while (captureRunning && audioRecord != null) {
                int read = audioRecord.read(shortBuffer, 0, shortBuffer.length);
                if (read <= 0) {
                    continue;
                }
                double rms = rmsLevel(shortBuffer, read);
                String currentState = AssistantStateStore.buildSnapshot(appContext).getString("state", "idle");
                if ("speaking".equalsIgnoreCase(currentState) && rms > INTERRUPT_THRESHOLD && (System.currentTimeMillis() - lastInterruptAt) > INTERRUPT_COOLDOWN_MS) {
                    lastInterruptAt = System.currentTimeMillis();
                    interruptVoice();
                }
                if (AssistantStateStore.isMuted(appContext)) {
                    continue;
                }
                byte[] pcmBytes = shortsToBytes(shortBuffer, read);
                JSONObject payload = jsonWithType("audio_chunk");
                try {
                    payload.put("audio", Base64.encodeToString(pcmBytes, Base64.NO_WRAP));
                } catch (Exception ignored) {
                }
                sendWebSocketEvent(payload);
            }
        }, "jarvis-assistant-capture");
        captureThread.setDaemon(true);
        captureThread.start();
    }

    private synchronized void stopVoiceSessionInternal(boolean stopService) {
        voiceConnecting = false;
        captureRunning = false;
        voiceActive = false;
        if (captureThread != null) {
            captureThread.interrupt();
            captureThread = null;
        }
        if (audioRecord != null) {
            try {
                audioRecord.stop();
            } catch (Exception ignored) {
            }
            audioRecord.release();
            audioRecord = null;
        }
        stopCurrentPlayback();
        clearPlaybackQueue();
        if (webSocket != null) {
            try {
                webSocket.send(jsonWithType("hangup").toString());
            } catch (Exception ignored) {
            }
            try {
                webSocket.close(1000, "client_stop");
            } catch (Exception ignored) {
            }
            webSocket = null;
        }
        abandonAudioFocus();
        updateAudioRoute();
        AssistantStateStore.clearConversationState(appContext, !stopService);
        if (!stopService) {
            AssistantStateStore.updateRuntimeState(appContext, "armed", "armed", false);
        }
    }

    private void stopCurrentPlayback() {
        synchronized (playbackLock) {
            if (mediaPlayer != null) {
                try {
                    mediaPlayer.stop();
                } catch (Exception ignored) {
                }
                try {
                    mediaPlayer.release();
                } catch (Exception ignored) {
                }
                mediaPlayer = null;
            }
        }
    }

    private synchronized void handleSocketTermination(boolean failure, String message) {
        voiceConnecting = false;
        captureRunning = false;
        voiceActive = false;
        if (captureThread != null) {
            captureThread.interrupt();
            captureThread = null;
        }
        if (audioRecord != null) {
            try {
                audioRecord.stop();
            } catch (Exception ignored) {
            }
            audioRecord.release();
            audioRecord = null;
        }
        stopCurrentPlayback();
        clearPlaybackQueue();
        webSocket = null;
        abandonAudioFocus();
        updateAudioRoute();
        AssistantStateStore.clearConversationState(appContext, AssistantStateStore.isServiceActive(appContext));
        if (failure && !TextUtils.isEmpty(message)) {
            AssistantStateStore.setLastError(appContext, message);
            AssistantStateStore.updateRuntimeState(appContext, "error", "error", false);
        } else if (AssistantStateStore.isServiceActive(appContext)) {
            AssistantStateStore.updateRuntimeState(appContext, "armed", "armed", false);
        }
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(appContext);
    }

    private boolean hasMicPermission() {
        return ContextCompat.checkSelfPermission(appContext, android.Manifest.permission.RECORD_AUDIO)
            == android.content.pm.PackageManager.PERMISSION_GRANTED;
    }

    private void requestAudioFocus() {
        if (audioManager == null) {
            return;
        }
        try {
            audioManager.setMode(AudioManager.MODE_IN_COMMUNICATION);
            audioManager.setSpeakerphoneOn(true);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                AudioAttributes attributes = new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build();
                audioFocusRequest = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                    .setAudioAttributes(attributes)
                    .setAcceptsDelayedFocusGain(false)
                    .setOnAudioFocusChangeListener(audioFocusChangeListener)
                    .build();
                audioManager.requestAudioFocus(audioFocusRequest);
            } else {
                audioManager.requestAudioFocus(audioFocusChangeListener, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN_TRANSIENT);
            }
        } catch (Exception ignored) {
        }
    }

    private void abandonAudioFocus() {
        if (audioManager == null) {
            return;
        }
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && audioFocusRequest != null) {
                audioManager.abandonAudioFocusRequest(audioFocusRequest);
            } else {
                audioManager.abandonAudioFocus(audioFocusChangeListener);
            }
            audioManager.setMode(AudioManager.MODE_NORMAL);
            audioManager.setSpeakerphoneOn(false);
        } catch (Exception ignored) {
        }
    }

    private void updateAudioRoute() {
        if (audioManager == null) {
            AssistantStateStore.setAudioRoute(appContext, "");
            return;
        }
        String route = audioManager.isBluetoothScoOn() ? "bluetooth" : audioManager.isSpeakerphoneOn() ? "speaker" : "earpiece";
        AssistantStateStore.setAudioRoute(appContext, route);
    }

    private void handleAudioFocusChange(int focusChange) {
        switch (focusChange) {
            case AudioManager.AUDIOFOCUS_LOSS:
            case AudioManager.AUDIOFOCUS_LOSS_TRANSIENT:
                stopCurrentPlayback();
                clearPlaybackQueue();
                if (voiceActive || voiceConnecting || webSocket != null) {
                    AssistantStateStore.updateRuntimeState(
                        appContext,
                        "suspended",
                        voiceConnecting ? "connecting" : "active",
                        webSocket != null
                    );
                    AssistantPlugin.notifyAssistantState();
                    JarvisAssistantForegroundService.requestRefresh(appContext);
                }
                break;
            case AudioManager.AUDIOFOCUS_GAIN:
                updateAudioRoute();
                if (voiceConnecting) {
                    AssistantStateStore.updateRuntimeState(appContext, "connecting", "connecting", webSocket != null);
                } else if (voiceActive || webSocket != null) {
                    AssistantStateStore.updateRuntimeState(
                        appContext,
                        mediaPlayer != null ? "speaking" : "listening",
                        "active",
                        webSocket != null
                    );
                }
                AssistantPlugin.notifyAssistantState();
                JarvisAssistantForegroundService.requestRefresh(appContext);
                break;
            default:
                break;
        }
    }

    private boolean isNetworkAvailable() {
        if (connectivityManager == null) {
            return true;
        }
        try {
            Network activeNetwork = connectivityManager.getActiveNetwork();
            if (activeNetwork == null) {
                return false;
            }
            NetworkCapabilities capabilities = connectivityManager.getNetworkCapabilities(activeNetwork);
            return capabilities != null && capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET);
        } catch (Exception ignored) {
            return true;
        }
    }

    private void handleNetworkAvailabilityChange(boolean available) {
        AssistantStateStore.setNetworkAvailable(appContext, available);
        if (!available) {
            if (voiceActive || voiceConnecting || webSocket != null) {
            AssistantStateStore.setLastError(appContext, "Network unavailable. Waiting for connectivity.");
            AssistantStateStore.updateRuntimeState(
                appContext,
                "suspended",
                    voiceConnecting ? "connecting" : "network_wait",
                    false
                );
            }
            AssistantPlugin.notifyAssistantState();
            JarvisAssistantForegroundService.requestRefresh(appContext);
            return;
        }

        if (AssistantStateStore.isServiceActive(appContext) && !voiceActive && !voiceConnecting && webSocket == null) {
            String currentState = AssistantStateStore.buildSnapshot(appContext).getString("state", "idle");
            if ("suspended".equalsIgnoreCase(currentState) || "error".equalsIgnoreCase(currentState)) {
                AssistantStateStore.clearLastError(appContext);
                AssistantStateStore.updateRuntimeState(appContext, "armed", "armed", false);
            }
        }
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(appContext);
    }

    private void sendWebSocketEvent(JSONObject payload) {
        synchronized (this) {
            if (webSocket != null) {
                webSocket.send(payload.toString());
            }
        }
    }

    private void setError(String message) {
        voiceConnecting = false;
        AssistantStateStore.setLastError(appContext, message);
        AssistantStateStore.updateRuntimeState(appContext, "error", "error", false);
        AssistantAuditStore.record(appContext, "runtime", "error", "Assistant error", message);
        performHapticCue("error");
        AssistantPlugin.notifyAssistantState();
        JarvisAssistantForegroundService.requestRefresh(appContext);
    }

    private void performHapticCue(String cue) {
        if (TextUtils.isEmpty(cue)) {
            return;
        }
        long now = System.currentTimeMillis();
        if (cue.equals(lastHapticCue) && (now - lastHapticCueAt) < 500L) {
            return;
        }
        lastHapticCue = cue;
        lastHapticCueAt = now;
        try {
            Vibrator vibrator;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                VibratorManager vibratorManager = (VibratorManager) appContext.getSystemService(Context.VIBRATOR_MANAGER_SERVICE);
                vibrator = vibratorManager != null ? vibratorManager.getDefaultVibrator() : null;
            } else {
                vibrator = (Vibrator) appContext.getSystemService(Context.VIBRATOR_SERVICE);
            }
            if (vibrator == null || !vibrator.hasVibrator()) {
                return;
            }

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                switch (cue) {
                    case "listening":
                        vibrator.vibrate(VibrationEffect.createOneShot(20L, 80));
                        return;
                    case "thinking":
                        vibrator.vibrate(VibrationEffect.createOneShot(14L, 60));
                        return;
                    case "speaking":
                        vibrator.vibrate(VibrationEffect.createOneShot(24L, 100));
                        return;
                    case "done":
                        vibrator.vibrate(VibrationEffect.createOneShot(18L, 70));
                        return;
                    case "error":
                        vibrator.vibrate(VibrationEffect.createWaveform(new long[] {0L, 24L, 40L, 40L}, -1));
                        return;
                    default:
                        return;
                }
            }

            switch (cue) {
                case "error":
                    vibrator.vibrate(new long[] {0L, 24L, 40L, 40L}, -1);
                    break;
                case "speaking":
                    vibrator.vibrate(24L);
                    break;
                case "thinking":
                    vibrator.vibrate(14L);
                    break;
                case "done":
                    vibrator.vibrate(18L);
                    break;
                case "listening":
                default:
                    vibrator.vibrate(20L);
                    break;
            }
        } catch (Exception ignored) {
        }
    }

    private synchronized void enqueueAudio(byte[] audioBytes) {
        try {
            File directory = new File(appContext.getCacheDir(), "assistant_audio");
            if (!directory.exists()) {
                directory.mkdirs();
            }
            File file = File.createTempFile("chunk_", ".mp3", directory);
            try (FileOutputStream outputStream = new FileOutputStream(file)) {
                outputStream.write(audioBytes);
            }
            playbackQueue.add(file);
            AssistantStateStore.updatePlayback(appContext, playbackQueue.size() + (mediaPlayer != null ? 1 : 0), null, null);
            if (mediaPlayer == null) {
                playNextChunk();
            }
        } catch (Exception error) {
            setError("Audio playback failed: " + error.getMessage());
        }
    }

    private void clearPlaybackQueue() {
        synchronized (playbackLock) {
            while (!playbackQueue.isEmpty()) {
                File file = playbackQueue.poll();
                if (file != null) {
                    file.delete();
                }
            }
            AssistantStateStore.updatePlayback(appContext, 0, null, nowIso());
        }
    }

    private void playNextChunk() {
        synchronized (playbackLock) {
            File next = playbackQueue.poll();
            AssistantStateStore.updatePlayback(appContext, playbackQueue.size() + (next != null ? 1 : 0), null, null);
            if (next == null) {
                if (voiceActive) {
                    AssistantStateStore.updateRuntimeState(appContext, "listening", "active", true);
                    AssistantStateStore.updatePlayback(appContext, 0, null, nowIso());
                    AssistantPlugin.notifyAssistantState();
                    JarvisAssistantForegroundService.requestRefresh(appContext);
                }
                return;
            }
            try {
                mediaPlayer = new MediaPlayer();
                mediaPlayer.setDataSource(next.getAbsolutePath());
                mediaPlayer.setOnPreparedListener(player -> {
                    AssistantStateStore.updateRuntimeState(appContext, "speaking", "active", true);
                    AssistantStateStore.updatePlayback(appContext, playbackQueue.size() + 1, nowIso(), null);
                    performHapticCue("speaking");
                    AssistantPlugin.notifyAssistantState();
                    JarvisAssistantForegroundService.requestRefresh(appContext);
                    player.start();
                });
                mediaPlayer.setOnCompletionListener(player -> {
                    try {
                        player.release();
                    } catch (Exception ignored) {
                    }
                    mediaPlayer = null;
                    next.delete();
                    playNextChunk();
                });
                mediaPlayer.setOnErrorListener((player, what, extra) -> {
                    try {
                        player.release();
                    } catch (Exception ignored) {
                    }
                    mediaPlayer = null;
                    next.delete();
                    setError("Audio playback failed on the device.");
                    playNextChunk();
                    return true;
                });
                mediaPlayer.prepareAsync();
            } catch (Exception error) {
                mediaPlayer = null;
                next.delete();
                setError("Audio playback failed: " + error.getMessage());
            }
        }
    }

    private static byte[] shortsToBytes(short[] buffer, int length) {
        ByteBuffer byteBuffer = ByteBuffer.allocate(length * 2);
        byteBuffer.order(ByteOrder.LITTLE_ENDIAN);
        for (int index = 0; index < length; index += 1) {
            byteBuffer.putShort(buffer[index]);
        }
        return byteBuffer.array();
    }

    private static double rmsLevel(short[] buffer, int length) {
        if (length <= 0) {
            return 0.0d;
        }
        double sum = 0.0d;
        for (int index = 0; index < length; index += 1) {
            double normalized = buffer[index] / 32768.0d;
            sum += normalized * normalized;
        }
        return Math.sqrt(sum / length);
    }

    private static JSONObject jsonWithType(String type) {
        JSONObject payload = new JSONObject();
        try {
            payload.put("type", type);
        } catch (Exception ignored) {
        }
        return payload;
    }

    private static String buildWebSocketUrl(String baseUrl, String sessionId) {
        String normalized = baseUrl.replaceFirst("^http", "ws");
        return normalized + "/android/calls/ws/" + sessionId;
    }

    private static String nowIso() {
        return Instant.now().toString();
    }

    private final class AssistantSocketListener extends WebSocketListener {
        @Override
        public void onOpen(WebSocket webSocket, Response response) {
            sendWebSocketEvent(jsonWithType("start"));
            beginAudioCapture();
            AssistantAuditStore.record(appContext, "voice", "success", "Voice websocket opened", "Native voice websocket connected.");
            AssistantPlugin.notifyAssistantState();
            JarvisAssistantForegroundService.requestRefresh(appContext);
        }

        @Override
        public void onMessage(WebSocket webSocket, String text) {
            try {
                JSONObject payload = new JSONObject(text);
                String type = payload.optString("type", "").toLowerCase();
                switch (type) {
                    case "ready":
                        AssistantStateStore.updateRuntimeState(appContext, "connecting", "connecting", true);
                        AssistantStateStore.updateSession(
                            appContext,
                            payload.optJSONObject("session") != null ? payload.optJSONObject("session").optString("session_id", "") : "",
                            payload.optJSONObject("session") != null ? payload.optJSONObject("session").optString("status", "connecting") : "connecting",
                            true
                        );
                        if (payload.optJSONObject("settings") != null) {
                            AssistantStateStore.updateWakeWord(appContext, payload.optJSONObject("settings").optString("wake_word", "jarvis"));
                        }
                        break;
                    case "state":
                        String nextState = payload.optString("state", "");
                        if (!TextUtils.isEmpty(nextState)) {
                            AssistantStateStore.updateRuntimeState(appContext, nextState, "active", true);
                            if ("listening".equalsIgnoreCase(nextState) || "wake".equalsIgnoreCase(nextState) || "interrupted".equalsIgnoreCase(nextState)) {
                                performHapticCue("listening");
                            } else if ("processing".equalsIgnoreCase(nextState) || "thinking_fast".equalsIgnoreCase(nextState)) {
                                performHapticCue("thinking");
                            } else if ("speaking".equalsIgnoreCase(nextState)) {
                                performHapticCue("speaking");
                            }
                        }
                        break;
                    case "call_status":
                        String status = payload.optString("status", "");
                        if (TextUtils.isEmpty(status)) {
                            break;
                        }
                        AssistantStateStore.updateRuntimeState(appContext, "ended".equals(status) ? "armed" : status, status, !"ended".equals(status));
                        if ("ended".equals(status) || "rejected".equals(status)) {
                            voiceActive = false;
                        }
                        break;
                    case "wake_word":
                        AssistantStateStore.updateWakeWord(appContext, payload.optString("wake_word", "jarvis"));
                        break;
                    case "partial_transcript":
                        AssistantStateStore.updatePartialTranscript(appContext, payload.optString("text", ""));
                        break;
                    case "final_transcript":
                        AssistantStateStore.updateFinalTranscript(appContext, payload.optString("text", ""));
                        AssistantStateStore.updateRuntimeState(appContext, "processing", "active", true);
                        performHapticCue("thinking");
                        break;
                    case "response_text":
                        AssistantStateStore.updateResponseText(appContext, payload.optString("text", ""));
                        break;
                    case "audio_chunk":
                        enqueueAudio(Base64.decode(payload.optString("audio", ""), Base64.DEFAULT));
                        break;
                    case "interrupted":
                        clearPlaybackQueue();
                        AssistantStateStore.updateRuntimeState(appContext, "interrupted", "active", true);
                        performHapticCue("listening");
                        break;
                    case "error":
                        setError(payload.optString("message", "Assistant voice failed."));
                        break;
                    case "ping":
                    default:
                        break;
                }
            } catch (Exception error) {
                setError("Assistant message parse failed: " + error.getMessage());
            }
            AssistantPlugin.notifyAssistantState();
            JarvisAssistantForegroundService.requestRefresh(appContext);
        }

        @Override
        public void onClosing(WebSocket webSocket, int code, String reason) {
            webSocket.close(code, reason);
        }

        @Override
        public void onClosed(WebSocket webSocket, int code, String reason) {
            AssistantAuditStore.record(appContext, "voice", "success", "Voice websocket closed", TextUtils.isEmpty(reason) ? "Voice websocket closed normally." : reason);
            performHapticCue("done");
            handleSocketTermination(false, reason);
        }

        @Override
        public void onFailure(WebSocket webSocket, Throwable t, Response response) {
            AssistantAuditStore.record(appContext, "voice", "error", "Voice websocket failed", t != null ? t.getMessage() : "unknown error");
            handleSocketTermination(true, "Assistant connection failed: " + (t != null ? t.getMessage() : "unknown error"));
        }
    }
}
