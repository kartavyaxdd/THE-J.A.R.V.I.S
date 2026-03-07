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
    val statusMessage: String = "Idle",
    val error: String? = null
)

@HiltViewModel
class VoiceViewModel @Inject constructor(
    private val repository: JarvisRepository,
    private val webSocketManager: WebSocketManager,
    private val preferencesManager: PreferencesManager,
    private val activityFeedStore: ActivityFeedStore,
    @ApplicationContext private val context: Context
) : ViewModel() {
    
    private val _uiState = MutableStateFlow(VoiceUiState())
    val uiState: StateFlow<VoiceUiState> = _uiState.asStateFlow()
    private val json = Json { ignoreUnknownKeys = true }
    
    init {
        observeWebSocket()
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
                            statusMessage = data.state.replaceFirstChar { c -> c.uppercase() }
                        )
                    }
                }
                is ApiResult.Error -> Unit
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
                                statusMessage = if (it.isActive) "Disconnected. Tap again to retry." else "Idle"
                            )
                        }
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
                        _uiState.update { it.copy(isSpeaking = true, statusMessage = "Speaking...") }
                    }
                    is WebSocketEvent.Error -> {
                        _uiState.update {
                            it.copy(
                                error = event.error,
                                statusMessage = "Voice error"
                            )
                        }
                        activityFeedStore.record(
                            source = "voice",
                            title = "Voice error",
                            detail = event.error,
                            status = ActivityFeedStatus.ERROR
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
                            it.copy(isListening = true, isSpeaking = false, statusMessage = "Listening...")
                        }
                        "speaking" -> _uiState.update {
                            it.copy(isListening = false, isSpeaking = true, statusMessage = "Speaking...")
                        }
                        "off" -> _uiState.update {
                            it.copy(isActive = false, isListening = false, isSpeaking = false, statusMessage = "Idle")
                        }
                        else -> _uiState.update {
                            it.copy(isListening = false, isSpeaking = false, statusMessage = "Ready")
                        }
                    }
                }
                "partial_transcript", "final_transcript" -> {
                    payload["text"]?.jsonPrimitive?.content?.let { text ->
                        _uiState.update { it.copy(lastTranscript = text, statusMessage = "Heard you") }
                    }
                }
                "response_text" -> {
                    payload["text"]?.jsonPrimitive?.content?.let { text ->
                        _uiState.update { it.copy(lastResponse = text, isSpeaking = true, statusMessage = "Speaking...") }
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
            stopVoiceService()
            _uiState.update { 
                it.copy(
                    isActive = false,
                    isListening = false,
                    isSpeaking = false,
                    lastTranscript = "",
                    lastResponse = "",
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
