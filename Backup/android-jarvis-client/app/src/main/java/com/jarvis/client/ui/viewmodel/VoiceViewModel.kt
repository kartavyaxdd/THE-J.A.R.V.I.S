package com.jarvis.client.ui.viewmodel

import android.content.Context
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.BuildConfig
import com.jarvis.client.data.api.WebSocketEvent
import com.jarvis.client.data.api.WebSocketManager
import com.jarvis.client.data.local.PreferencesManager
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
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
    val error: String? = null
)

@HiltViewModel
class VoiceViewModel @Inject constructor(
    private val repository: JarvisRepository,
    private val webSocketManager: WebSocketManager,
    private val preferencesManager: PreferencesManager,
    @ApplicationContext private val context: Context
) : ViewModel() {
    
    private val _uiState = MutableStateFlow(VoiceUiState())
    val uiState: StateFlow<VoiceUiState> = _uiState.asStateFlow()
    
    init {
        observeWebSocket()
        checkVoiceStatus()
        loadSettings()
    }
    
    private fun loadSettings() {
        viewModelScope.launch {
            preferencesManager.wakeWordEnabled.collect { enabled ->
                _uiState.update { it.copy(wakeWordEnabled = enabled) }
            }
        }
    }
    
    private fun observeWebSocket() {
        viewModelScope.launch {
            webSocketManager.events.collect { event ->
                when (event) {
                    is WebSocketEvent.Connected -> {
                        _uiState.update { it.copy(isConnected = true) }
                    }
                    is WebSocketEvent.Disconnected -> {
                        _uiState.update { it.copy(isConnected = false) }
                    }
                    is WebSocketEvent.Message -> {
                        // Parse voice events
                        handleVoiceEvent(event.text)
                    }
                    is WebSocketEvent.Error -> {
                        _uiState.update { it.copy(error = event.error) }
                    }
                    else -> {}
                }
            }
        }
    }
    
    private fun handleVoiceEvent(json: String) {
        try {
            // Parse voice state updates from WebSocket
            when {
                json.contains("\"type\":\"state\"") -> {
                    val listening = json.contains("\"listening\":true")
                    val speaking = json.contains("\"speaking\":true")
                    _uiState.update { 
                        it.copy(
                            isListening = listening,
                            isSpeaking = speaking
                        )
                    }
                }
                json.contains("\"type\":\"transcript\"") -> {
                    val textMatch = Regex("\"text\":\"([^\"]+)\"").find(json)
                    textMatch?.groupValues?.get(1)?.let { text ->
                        _uiState.update { it.copy(lastTranscript = text) }
                    }
                }
                json.contains("\"type\":\"response\"") -> {
                    val textMatch = Regex("\"text\":\"([^\"]+)\"").find(json)
                    textMatch?.groupValues?.get(1)?.let { text ->
                        _uiState.update { it.copy(lastResponse = text) }
                    }
                }
            }
        } catch (e: Exception) {
            // Ignore parse errors
        }
    }
    
    private fun checkVoiceStatus() {
        viewModelScope.launch {
            when (val result = repository.getVoiceStatus()) {
                is ApiResult.Success -> {
                    _uiState.update { 
                        it.copy(
                            isActive = result.data.active,
                            isListening = result.data.listening,
                            isSpeaking = result.data.speaking
                        )
                    }
                }
                is ApiResult.Error -> {}
            }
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
            // Connect WebSocket
            val token = preferencesManager.authToken.first()
            webSocketManager.connect(BuildConfig.BASE_URL, token)
            
            _uiState.update { it.copy(isActive = true) }
        }
    }
    
    fun stopVoice() {
        viewModelScope.launch {
            webSocketManager.disconnect()
            _uiState.update { 
                it.copy(
                    isActive = false,
                    isListening = false,
                    isSpeaking = false,
                    lastTranscript = "",
                    lastResponse = ""
                )
            }
        }
    }
    
    fun setPermissionGranted(granted: Boolean) {
        _uiState.update { it.copy(hasPermission = granted) }
    }
    
    fun updateAudioLevel(level: Float) {
        _uiState.update { it.copy(audioLevel = level.coerceIn(0f, 1f)) }
    }
}
