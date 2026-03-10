package com.jarvis.client.ui.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.data.api.WebSocketEvent
import com.jarvis.client.data.api.WebSocketManager
import com.jarvis.client.data.activity.ActivityFeedStatus
import com.jarvis.client.data.activity.ActivityFeedStore
import com.jarvis.client.data.local.PreferencesManager
import com.jarvis.client.data.model.ChatSession
import com.jarvis.client.data.repository.AgentStreamEvent
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import javax.inject.Inject

private val clientOpenRegex = Regex("""\[CLIENT_OPEN:(https?://[^\]]+)]""", RegexOption.IGNORE_CASE)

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
    val isConnected: Boolean = true,
    val isRealtime: Boolean = false,
    val error: String? = null,
    val activityMessage: String? = null,
    val draftMessage: String = "",
    val pendingOpenUrl: String? = null,
    val pendingCount: Int = 0
)

private data class ParsedAgentResponse(
    val text: String,
    val openUrl: String?
)

@HiltViewModel
class ChatViewModel @Inject constructor(
    private val repository: JarvisRepository,
    private val webSocketManager: WebSocketManager,
    private val preferencesManager: PreferencesManager,
    private val activityFeedStore: ActivityFeedStore
) : ViewModel() {
    
    private val _uiState = MutableStateFlow(ChatUiState())
    val uiState: StateFlow<ChatUiState> = _uiState.asStateFlow()
    
    private var streamingContent = StringBuilder()
    
    init {
        loadDraft()
        loadSessions()
        restoreSession()
        observePendingQueue()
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
                    _uiState.update { it.copy(sessions = result.data, isConnected = true, error = null) }
                }
                is ApiResult.Error -> {
                    if (result.code == 401) {
                        handleUnauthorized(result.message)
                    } else {
                        _uiState.update { it.copy(isConnected = false, error = result.message) }
                    }
                }
            }
        }
    }
    
    private fun observeWebSocket() {
        viewModelScope.launch {
            webSocketManager.events.collect { event ->
                when (event) {
                    is WebSocketEvent.StreamChunk -> {
                        handleStreamChunk(event.chunk, event.done, event.sessionId)
                    }
                    is WebSocketEvent.Activity -> {
                        activityFeedStore.record(
                            source = "chat",
                            title = event.message,
                            detail = event.step,
                            status = ActivityFeedStatus.INFO
                        )
                        _uiState.update { it.copy(activityMessage = event.message) }
                    }
                    is WebSocketEvent.SearchResults -> {
                        // Can show search results in UI
                    }
                    is WebSocketEvent.Error -> {
                        activityFeedStore.record(
                            source = "chat",
                            title = "Realtime error",
                            detail = event.error,
                            status = ActivityFeedStatus.ERROR
                        )
                        _uiState.update { it.copy(error = event.error) }
                    }
                    else -> {}
                }
            }
        }
    }

    private fun restoreSession() {
        viewModelScope.launch {
            val storedSessionId = preferencesManager.sessionId.first()
            if (!storedSessionId.isNullOrBlank() && _uiState.value.currentSessionId == null) {
                loadChatHistory(storedSessionId)
            }
        }
    }

    private fun observePendingQueue() {
        viewModelScope.launch {
            repository.getPendingMessages().collect { pending ->
                _uiState.update { it.copy(pendingCount = pending.size) }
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
        activityFeedStore.record(
            source = "chat",
            title = if (_uiState.value.isRealtime) "Running agent request" else "Sending chat message",
            detail = message.take(120),
            status = ActivityFeedStatus.INFO
        )
        
        // Cache user message
        viewModelScope.launch {
            _uiState.value.currentSessionId?.let { sid ->
                repository.cacheMessage(sid, "user", message)
            }
        }
        
        // Send via REST API / agent API
        viewModelScope.launch {
            val existingSessionId = _uiState.value.currentSessionId
            if (_uiState.value.isRealtime) {
                streamAgentMessage(message, existingSessionId)
            } else {
                val result = repository.sendMessage(
                    message = message,
                    sessionId = existingSessionId,
                    realtime = false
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
                                isSending = false,
                                isConnected = true,
                                error = null
                            )
                        }
                        activityFeedStore.record(
                            source = "chat",
                            title = "Response received",
                            detail = response.response.take(140),
                            status = ActivityFeedStatus.SUCCESS
                        )

                        if (existingSessionId == null) {
                            repository.cacheMessage(response.sessionId, "user", message)
                        }

                        // Cache assistant message
                        repository.cacheMessage(response.sessionId, "assistant", response.response)

                        // Update session ID in preferences
                        preferencesManager.setSessionId(response.sessionId)
                    }
                    is ApiResult.Error -> {
                        if (result.code == 401) {
                            handleUnauthorized(result.message)
                        } else {
                            // Queue for retry
                            repository.queueMessage(message, _uiState.value.currentSessionId, _uiState.value.isRealtime)

                            _uiState.update {
                                it.copy(
                                    isSending = false,
                                    isConnected = false,
                                    error = "Message queued. Will retry when connected."
                                )
                            }
                            activityFeedStore.record(
                                source = "chat",
                                title = "Message queued",
                                detail = message.take(120),
                                status = ActivityFeedStatus.WARNING
                            )
                        }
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
                            isLoading = false,
                            isConnected = true,
                            error = null
                        )
                    }
                    
                    // Cache messages
                    repository.cacheMessages(sessionId, result.data.messages)
                }
                is ApiResult.Error -> {
                    if (result.code == 401) {
                        handleUnauthorized(result.message)
                        return@launch
                    }
                    // Load from cache
                    val cached = repository.getCachedMessages(sessionId).first()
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
                            isConnected = false,
                            error = "Loaded from cache"
                        )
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

    fun consumePendingOpenUrl() {
        _uiState.update { it.copy(pendingOpenUrl = null) }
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

    private suspend fun streamAgentMessage(message: String, existingSessionId: String?) {
        var resolvedSessionId = existingSessionId
        repository.streamAgent(message, existingSessionId, approved = true).collect { event ->
            when (event) {
                is AgentStreamEvent.Metadata -> {
                    resolvedSessionId = event.sessionId ?: resolvedSessionId
                    _uiState.update {
                        it.copy(
                            currentSessionId = resolvedSessionId,
                            isConnected = true,
                            error = null
                        )
                    }
                }
                is AgentStreamEvent.Activity -> {
                    activityFeedStore.record(
                        source = "agent",
                        title = event.message,
                        detail = event.step,
                        status = ActivityFeedStatus.INFO
                    )
                    _uiState.update {
                        it.copy(
                            activityMessage = event.message,
                            isConnected = true,
                            error = null
                        )
                    }
                }
                is AgentStreamEvent.Chunk -> {
                    handleStreamChunk(event.chunk, done = false, sessionId = resolvedSessionId)
                }
                is AgentStreamEvent.ClientAction -> {
                    if (event.action == "open_url" && !event.url.isNullOrBlank()) {
                        activityFeedStore.record(
                            source = "agent",
                            title = "Opened on device",
                            detail = event.url,
                            status = ActivityFeedStatus.SUCCESS
                        )
                        _uiState.update { it.copy(pendingOpenUrl = event.url) }
                    }
                }
                is AgentStreamEvent.Error -> {
                    if (event.message.contains("Unauthorized", ignoreCase = true)) {
                        handleUnauthorized(event.message)
                    } else {
                        repository.queueMessage(message, resolvedSessionId, _uiState.value.isRealtime)
                        _uiState.update {
                            it.copy(
                                isSending = false,
                                isStreaming = false,
                                activityMessage = null,
                                isConnected = false,
                                error = "Agent request failed. It has been queued for retry."
                            )
                        }
                        activityFeedStore.record(
                            source = "agent",
                            title = "Agent request failed",
                            detail = event.message,
                            status = ActivityFeedStatus.ERROR
                        )
                    }
                    return@collect
                }
                is AgentStreamEvent.Done -> {
                    val finalSessionId = event.sessionId ?: resolvedSessionId
                    handleStreamChunk("", done = true, sessionId = finalSessionId)
                    finalSessionId?.let { sid ->
                        if (existingSessionId == null) {
                            repository.cacheMessage(sid, "user", message)
                        }
                        preferencesManager.setSessionId(sid)
                    }
                    _uiState.update {
                        it.copy(
                            currentSessionId = finalSessionId ?: it.currentSessionId,
                            isSending = false,
                            isStreaming = false,
                            isConnected = true,
                            activityMessage = null,
                            error = null
                        )
                    }
                    activityFeedStore.record(
                        source = "agent",
                        title = "Agent request finished",
                        detail = message.take(120),
                        status = ActivityFeedStatus.SUCCESS
                    )
                }
            }
        }
    }

    private fun formatAgentResponse(response: com.jarvis.client.data.model.AgentResponse): ParsedAgentResponse {
        val openUrl = clientOpenRegex.find(response.response)?.groupValues?.getOrNull(1)
        val text = clientOpenRegex.replace(response.response, "").trim()
        if (text.isNotBlank()) {
            return ParsedAgentResponse(text = text, openUrl = openUrl)
        }
        val status = response.execution["status"].orEmpty()
        val fallback = if (response.mode == "respond_only" && status == "skipped") {
            "I couldn't execute that request from agent mode."
        } else {
            "I couldn't complete that request."
        }
        return ParsedAgentResponse(text = fallback, openUrl = openUrl)
    }

    private suspend fun handleUnauthorized(message: String) {
        preferencesManager.setAuthToken(null)
        preferencesManager.setAuthenticated(false)
        preferencesManager.setSessionId(null)
        _uiState.update {
            it.copy(
                isSending = false,
                isLoading = false,
                isConnected = false,
                error = if (message.isBlank()) "Session expired. Please log in again." else message,
                currentSessionId = null
            )
        }
    }
}
