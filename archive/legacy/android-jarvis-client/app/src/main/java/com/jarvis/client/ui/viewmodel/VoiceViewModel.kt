package com.jarvis.client.ui.viewmodel

import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.data.activity.ActivityFeedStatus
import com.jarvis.client.data.activity.ActivityFeedStore
import com.jarvis.client.data.api.WebSocketEvent
import com.jarvis.client.data.api.WebSocketManager
import com.jarvis.client.data.local.PreferencesManager
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import com.jarvis.client.service.MissionNotificationManager
import com.jarvis.client.service.VoicePlaybackManager
import com.jarvis.client.service.VoiceService
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import javax.inject.Inject

data class VoiceUiState(
    val isActive: Boolean = false,
    val isListening: Boolean = false,
    val isSpeaking: Boolean = false,
    val isConnected: Boolean = false,
    val hasPermission: Boolean = false,
    val wakeWordEnabled: Boolean = false,
    val lastTranscript: String = "",
    val lastResponse: String = "",
    val audioLevel: Float = 0f,
    val voicePhase: String = "idle",
    val statusMessage: String = "Idle",
    val error: String? = null,
    val playbackQueueDepth: Int = 0,
    val lastPlaybackError: String? = null,
    val lastPlaybackStartedAt: Long? = null,
    val lastPlaybackCompletedAt: Long? = null
)

@HiltViewModel
class VoiceViewModel @Inject constructor(
    private val repository: JarvisRepository,
    private val webSocketManager: WebSocketManager,
    private val preferencesManager: PreferencesManager,
    private val activityFeedStore: ActivityFeedStore,
    private val missionNotificationManager: MissionNotificationManager,
    private val voicePlaybackManager: VoicePlaybackManager,
    @ApplicationContext private val context: Context
) : ViewModel() {
    
    private val _uiState = MutableStateFlow(VoiceUiState())
    val uiState: StateFlow<VoiceUiState> = _uiState.asStateFlow()
    private val json = Json { ignoreUnknownKeys = true }
    
    init {
        observeWebSocket()
        observePlaybackTelemetry()
        loadSettings()
        refreshVoiceStatus()
    }
    
    private fun loadSettings() {
        viewModelScope.launch {
            preferencesManager.wakeWordEnabled.collect { enabled ->
                _uiState.update { it.copy(wakeWordEnabled = enabled) }
            }
        }
    }

    private fun refreshVoiceStatus() {
        viewModelScope.launch {
            when (val result = repository.getVoiceStatus()) {
                is ApiResult.Success -> {
                    val data = result.data
                    _uiState.update {
                        it.copy(
                            isConnected = data.active,
                            isActive = data.active,
                            isListening = data.listening,
                            isSpeaking = data.speaking,
                            voicePhase = data.state,
                            statusMessage = data.state.replaceFirstChar { c -> c.uppercase() }
                        )
                    }
                }
                is ApiResult.Error -> Unit
            }
        }
    }
    
    private fun observePlaybackTelemetry() {
        viewModelScope.launch {
            voicePlaybackManager.telemetry.collect { telemetry ->
                _uiState.update {
                    val phase = when {
                        telemetry.isPlaying -> "speaking"
                        it.isListening -> "listening"
                        it.isActive && it.isConnected && it.lastResponse.isNotBlank() -> "processing"
                        it.isActive && it.isConnected -> "ready"
                        it.isActive -> "connecting"
                        else -> "idle"
                    }
                    it.copy(
                        playbackQueueDepth = telemetry.queueDepth,
                        lastPlaybackError = telemetry.lastError,
                        lastPlaybackStartedAt = telemetry.lastPlaybackStartedAt,
                        lastPlaybackCompletedAt = telemetry.lastPlaybackCompletedAt,
                        isSpeaking = telemetry.isPlaying,
                        voicePhase = phase,
                        statusMessage = when (phase) {
                            "speaking" -> "Speaking..."
                            "listening" -> "Listening..."
                            "processing" -> "Preparing reply..."
                            "ready" -> "Ready"
                            "connecting" -> "Connecting..."
                            else -> it.statusMessage
                        }
                    )
                }
                if (!telemetry.lastError.isNullOrBlank()) {
                    activityFeedStore.record(
                        source = "voice",
                        title = "Playback issue",
                        detail = telemetry.lastError,
                        status = ActivityFeedStatus.WARNING
                    )
                    missionNotificationManager.notifyAlert(
                        title = "Voice playback issue",
                        message = telemetry.lastError
                    )
                }
            }
        }
    }

    private fun observeWebSocket() {
        viewModelScope.launch {
            webSocketManager.events.collect { event ->
                when (event) {
                    is WebSocketEvent.Connected -> {
                        _uiState.update {
                            it.copy(
                                isConnected = true,
                                voicePhase = "connecting",
                                statusMessage = "Connected. Starting voice session...",
                                error = null
                            )
                        }
                        activityFeedStore.record(
                            source = "voice",
                            title = "Voice connected",
                            detail = "Realtime voice socket is live",
                            status = ActivityFeedStatus.SUCCESS
                        )
                        if (_uiState.value.isActive) {
                            webSocketManager.send("""{"type":"start"}""")
                        }
                    }
                    is WebSocketEvent.Disconnected -> {
                        _uiState.update {
                            it.copy(
                                isConnected = false,
                                isListening = false,
                                isSpeaking = false,
                                voicePhase = if (it.isActive) "error" else "idle",
                                statusMessage = if (it.isActive) "Disconnected. Tap again to retry." else "Idle"
                            )
                        }
                        voicePlaybackManager.interrupt("Voice socket disconnected")
                        activityFeedStore.record(
                            source = "voice",
                            title = "Voice disconnected",
                            detail = "Realtime voice socket closed",
                            status = ActivityFeedStatus.WARNING
                        )
                    }
                    is WebSocketEvent.Message -> {
                        handleVoiceEvent(event.text)
                    }
                    is WebSocketEvent.Audio -> {
                        voicePlaybackManager.enqueueAudio(event.audioBase64, event.sentence)
                        _uiState.update {
                            it.copy(
                                isListening = false,
                                isSpeaking = true,
                                voicePhase = "speaking",
                                statusMessage = if (event.sentence.isNotBlank()) "Speaking back..." else "Speaking..."
                            )
                        }
                    }
                    is WebSocketEvent.Error -> {
                        _uiState.update {
                            it.copy(
                                error = event.error,
                                voicePhase = "error",
                                statusMessage = "Voice error"
                            )
                        }
                        activityFeedStore.record(
                            source = "voice",
                            title = "Voice error",
                            detail = event.error,
                            status = ActivityFeedStatus.ERROR
                        )
                        missionNotificationManager.notifyAlert(
                            title = "Voice error",
                            message = event.error
                        )
                    }
                    else -> {}
                }
            }
        }
    }
    
    private fun handleVoiceEvent(json: String) {
        try {
            val payload = this.json.parseToJsonElement(json).jsonObject
            when (payload["type"]?.jsonPrimitive?.content) {
                "state" -> {
                    when (payload["state"]?.jsonPrimitive?.content) {
                        "listening" -> _uiState.update {
                            it.copy(
                                isListening = true,
                                isSpeaking = false,
                                voicePhase = "listening",
                                statusMessage = "Listening..."
                            )
                        }
                        "speaking" -> _uiState.update {
                            it.copy(
                                isListening = false,
                                isSpeaking = true,
                                voicePhase = "speaking",
                                statusMessage = "Speaking..."
                            )
                        }
                        "off" -> _uiState.update {
                            it.copy(
                                isActive = false,
                                isListening = false,
                                isSpeaking = false,
                                voicePhase = "idle",
                                statusMessage = "Idle"
                            )
                        }
                        else -> _uiState.update {
                            it.copy(
                                isListening = false,
                                isSpeaking = false,
                                voicePhase = "processing",
                                statusMessage = "Ready"
                            )
                        }
                    }
                }
                "partial_transcript", "final_transcript" -> {
                    payload["text"]?.jsonPrimitive?.content?.let { text ->
                        voicePlaybackManager.interrupt("Interrupted by user speech")
                        _uiState.update {
                            it.copy(
                                lastTranscript = text,
                                isSpeaking = false,
                                isListening = payload["type"]?.jsonPrimitive?.content == "partial_transcript",
                                voicePhase = "processing",
                                statusMessage = "Heard you"
                            )
                        }
                    }
                }
                "response_text" -> {
                    payload["text"]?.jsonPrimitive?.content?.let { text ->
                        _uiState.update {
                            it.copy(
                                lastResponse = text,
                                isSpeaking = true,
                                voicePhase = "processing",
                                statusMessage = "Preparing reply..."
                            )
                        }
                        activityFeedStore.record(
                            source = "voice",
                            title = "Voice response",
                            detail = text.take(140),
                            status = ActivityFeedStatus.INFO
                        )
                    }
                }
                "error" -> {
                    _uiState.update {
                        it.copy(
                            error = payload["message"]?.jsonPrimitive?.content ?: "Voice error",
                            voicePhase = "error",
                            statusMessage = "Voice error"
                        )
                    }
                }
            }
        } catch (_: Exception) {
            // Ignore parse errors
        }
    }
    
    fun toggleVoice() {
        if (_uiState.value.isActive) {
            stopVoice()
        } else {
            startVoice()
        }
    }
    
    private fun startVoice() {
        viewModelScope.launch {
            _uiState.update {
                it.copy(
                    isActive = true,
                    error = null,
                    voicePhase = "connecting",
                    statusMessage = "Connecting..."
                )
            }
            startVoiceService()
            webSocketManager.connect()
            activityFeedStore.record(
                source = "voice",
                title = "Starting voice mode",
                detail = "Connecting microphone and realtime socket",
                status = ActivityFeedStatus.INFO
            )
        }
    }
    
    fun stopVoice() {
        viewModelScope.launch {
            webSocketManager.send("""{"type":"stop"}""")
            webSocketManager.disconnect()
            voicePlaybackManager.stop()
            stopVoiceService()
            _uiState.update { 
                it.copy(
                    isActive = false,
                    isListening = false,
                    isSpeaking = false,
                    lastTranscript = "",
                    lastResponse = "",
                    voicePhase = "idle",
                    statusMessage = "Idle",
                    error = null
                )
            }
            activityFeedStore.record(
                source = "voice",
                title = "Voice stopped",
                detail = "Foreground voice service stopped",
                status = ActivityFeedStatus.INFO
            )
        }
    }
    
    fun setPermissionGranted(granted: Boolean) {
        _uiState.update { it.copy(hasPermission = granted) }
    }
    
    fun updateAudioLevel(level: Float) {
        _uiState.update { it.copy(audioLevel = level.coerceIn(0f, 1f)) }
    }

    private fun startVoiceService() {
        val intent = Intent(context, VoiceService::class.java).apply {
            action = VoiceService.ACTION_START
        }
        ContextCompat.startForegroundService(context, intent)
    }

    private fun stopVoiceService() {
        val intent = Intent(context, VoiceService::class.java).apply {
            action = VoiceService.ACTION_STOP
        }
        context.startService(intent)
    }
}
