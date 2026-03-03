package com.jarvis.client.ui.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.data.api.WebSocketEvent
import com.jarvis.client.data.api.WebSocketManager
import com.jarvis.client.data.local.ChatMessageEntity
import com.jarvis.client.data.local.PreferencesManager
import com.jarvis.client.data.model.ChatSession
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import javax.inject.Inject

data class ChatMessage(
    val id: Long = 0,
    val role: String,
    val content: String,
    val isStreaming: Boolean = false,
    val timestamp: Long = System.currentTimeMillis()
)

data class ChatUiState(
    val messages: List<ChatMessage> = emptyList(),
    val sessions: List<ChatSession> = emptyList(),
    val currentSessionId: String? = null,
    val isLoading: Boolean = false,
    val isSending: Boolean = false,
    val isStreaming: Boolean = false,
    val isConnected: Boolean = false,
    val isRealtime: Boolean = false,
    val error: String? = null,
    val activityMessage: String? = null,
    val draftMessage: String = ""
)

@HiltViewModel
class ChatViewModel @Inject constructor(
    private val repository: JarvisRepository,
    private val webSocketManager: WebSocketManager,
    private val preferencesManager: PreferencesManager
) : ViewModel() {
    
    private val _uiState = MutableStateFlow(ChatUiState())
    val uiState: StateFlow<ChatUiState> = _uiState.asStateFlow()
    
    private var streamingContent = StringBuilder()
    
    init {
        loadDraft()
        loadSessions()
        observeWebSocket()
    }
    
    private fun loadDraft() {
        viewModelScope.launch {
            preferencesManager.draftMessage.collect { draft ->
                if (!draft.isNullOrEmpty()) {
                    _uiState.update { it.copy(draftMessage = draft) }
                }
            }
        }
    }
    
    private fun loadSessions() {
        viewModelScope.launch {
            when (val result = repository.getChatSessions()) {
                is ApiResult.Success -> {
                    _uiState.update { it.copy(sessions = result.data) }
                }
                is ApiResult.Error -> {}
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
                    is WebSocketEvent.StreamChunk -> {
                        handleStreamChunk(event.chunk, event.done, event.sessionId)
                    }
                    is WebSocketEvent.Activity -> {
                        _uiState.update { it.copy(activityMessage = event.message) }
                    }
                    is WebSocketEvent.SearchResults -> {
                        // Can show search results in UI
                    }
                    is WebSocketEvent.Error -> {
                        _uiState.update { it.copy(error = event.error) }
                    }
                    else -> {}
                }
            }
        }
    }
    
    private fun handleStreamChunk(chunk: String, done: Boolean, sessionId: String?) {
        if (done) {
            val finalContent = streamingContent.toString()
            streamingContent.clear()
            
            _uiState.update { state ->
                val messages = state.messages.toMutableList()
                val lastIndex = messages.indexOfLast { it.role == "assistant" && it.isStreaming }
                if (lastIndex >= 0) {
                    messages[lastIndex] = messages[lastIndex].copy(
                        content = finalContent,
                        isStreaming = false
                    )
                }
                state.copy(
                    messages = messages,
                    isStreaming = false,
                    isSending = false,
                    currentSessionId = sessionId ?: state.currentSessionId,
                    activityMessage = null
                )
            }
            
            // Cache the message
            viewModelScope.launch {
                _uiState.value.currentSessionId?.let { sid ->
                    repository.cacheMessage(sid, "assistant", finalContent)
                }
            }
        } else {
            streamingContent.append(chunk)
            
            _uiState.update { state ->
                val messages = state.messages.toMutableList()
                val lastIndex = messages.indexOfLast { it.role == "assistant" && it.isStreaming }
                if (lastIndex >= 0) {
                    messages[lastIndex] = messages[lastIndex].copy(content = streamingContent.toString())
                } else if (chunk.isNotEmpty()) {
                    messages.add(ChatMessage(
                        role = "assistant",
                        content = streamingContent.toString(),
                        isStreaming = true
                    ))
                }
                state.copy(messages = messages, isStreaming = true)
            }
        }
    }
    
    fun sendMessage(message: String) {
        if (message.isBlank()) return
        
        // Clear draft
        viewModelScope.launch {
            preferencesManager.setDraftMessage(null)
        }
        
        // Add user message to UI
        val userMessage = ChatMessage(role = "user", content = message)
        _uiState.update { state ->
            state.copy(
                messages = state.messages + userMessage,
                isSending = true,
                draftMessage = "",
                error = null
            )
        }
        
        // Cache user message
        viewModelScope.launch {
            _uiState.value.currentSessionId?.let { sid ->
                repository.cacheMessage(sid, "user", message)
            }
        }
        
        // Send via REST API
        viewModelScope.launch {
            val result = repository.sendMessage(
                message = message,
                sessionId = _uiState.value.currentSessionId,
                realtime = _uiState.value.isRealtime
            )
            
            when (result) {
                is ApiResult.Success -> {
                    val response = result.data
                    val assistantMessage = ChatMessage(
                        role = "assistant",
                        content = response.response
                    )
                    
                    _uiState.update { state ->
                        state.copy(
                            messages = state.messages + assistantMessage,
                            currentSessionId = response.sessionId,
                            isSending = false
                        )
                    }
                    
                    // Cache assistant message
                    repository.cacheMessage(response.sessionId, "assistant", response.response)
                    
                    // Update session ID in preferences
                    preferencesManager.setSessionId(response.sessionId)
                }
                is ApiResult.Error -> {
                    // Queue for retry
                    repository.queueMessage(message, _uiState.value.currentSessionId, _uiState.value.isRealtime)
                    
                    _uiState.update { 
                        it.copy(
                            isSending = false,
                            error = "Message queued. Will retry when connected."
                        )
                    }
                }
            }
        }
    }
    
    fun loadChatHistory(sessionId: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true) }
            
            when (val result = repository.getChatHistory(sessionId)) {
                is ApiResult.Success -> {
                    val messages = result.data.messages.map { msg ->
                        ChatMessage(
                            role = msg.role,
                            content = msg.content
                        )
                    }
                    _uiState.update { 
                        it.copy(
                            messages = messages,
                            currentSessionId = sessionId,
                            isLoading = false
                        )
                    }
                    
                    // Cache messages
                    repository.cacheMessages(sessionId, result.data.messages)
                }
                is ApiResult.Error -> {
                    // Load from cache
                    repository.getCachedMessages(sessionId).collect { cached ->
                        val messages = cached.map { entity ->
                            ChatMessage(
                                id = entity.id,
                                role = entity.role,
                                content = entity.content,
                                timestamp = entity.timestamp
                            )
                        }
                        _uiState.update { 
                            it.copy(
                                messages = messages,
                                currentSessionId = sessionId,
                                isLoading = false,
                                error = "Loaded from cache"
                            )
                        }
                    }
                }
            }
        }
    }
    
    fun toggleRealtimeMode() {
        _uiState.update { it.copy(isRealtime = !it.isRealtime) }
    }
    
    fun updateDraft(message: String) {
        _uiState.update { it.copy(draftMessage = message) }
        viewModelScope.launch {
            preferencesManager.setDraftMessage(message)
        }
    }
    
    fun clearError() {
        _uiState.update { it.copy(error = null) }
    }
    
    fun newChat() {
        _uiState.update { 
            it.copy(
                messages = emptyList(),
                currentSessionId = null
            )
        }
        viewModelScope.launch {
            preferencesManager.setSessionId(null)
        }
    }
    
    fun refresh() {
        loadSessions()
        _uiState.value.currentSessionId?.let { loadChatHistory(it) }
    }
}
