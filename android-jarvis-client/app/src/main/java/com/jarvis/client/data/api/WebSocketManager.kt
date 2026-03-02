package com.jarvis.client.data.api

import io.ktor.client.*
import io.ktor.client.engine.cio.*
import io.ktor.client.plugins.websocket.*
import io.ktor.websocket.*
import kotlinx.coroutines.*
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.*
import kotlinx.serialization.json.Json
import java.util.concurrent.atomic.AtomicBoolean
import javax.inject.Inject
import javax.inject.Singleton

sealed class WebSocketEvent {
    data class Message(val text: String) : WebSocketEvent()
    data class StreamChunk(val chunk: String, val done: Boolean, val sessionId: String? = null) : WebSocketEvent()
    data class SearchResults(val results: List<Map<String, String>>) : WebSocketEvent()
    data class Activity(val step: String, val message: String) : WebSocketEvent()
    data class Audio(val audioBase64: String, val sentence: String) : WebSocketEvent()
    data class Error(val error: String) : WebSocketEvent()
    object Connected : WebSocketEvent()
    object Disconnected : WebSocketEvent()
    object Ping : WebSocketEvent()
}

@Singleton
class WebSocketManager @Inject constructor() {
    
    private val client = HttpClient(CIO) {
        install(WebSockets) {
            pingInterval = 30_000
        }
    }
    
    private var session: DefaultClientWebSocketSession? = null
    private val _events = MutableSharedFlow<WebSocketEvent>(replay = 0)
    val events: SharedFlow<WebSocketEvent> = _events.asSharedFlow()
    
    private val isConnected = AtomicBoolean(false)
    private var connectionJob: Job? = null
    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    
    private val json = Json { 
        ignoreUnknownKeys = true 
        isLenient = true
    }
    
    suspend fun connect(baseUrl: String, authToken: String?) {
        if (isConnected.get()) return
        
        val wsUrl = baseUrl
            .replace("https://", "wss://")
            .replace("http://", "ws://")
        
        connectionJob = scope.launch {
            var retryCount = 0
            val maxRetries = 5
            
            while (isActive && retryCount < maxRetries) {
                try {
                    client.webSocketSession("$wsUrl/voice/ws") {
                        session = this
                        isConnected.set(true)
                        _events.emit(WebSocketEvent.Connected)
                        retryCount = 0
                        
                        try {
                            for (frame in incoming) {
                                when (frame) {
                                    is Frame.Text -> {
                                        val text = frame.readText()
                                        parseAndEmitEvent(text)
                                    }
                                    is Frame.Ping -> {
                                        send(Frame.Pong(frame.data))
                                    }
                                    else -> {}
                                }
                            }
                        } catch (e: Exception) {
                            _events.emit(WebSocketEvent.Error(e.message ?: "WebSocket error"))
                        }
                    }
                } catch (e: Exception) {
                    isConnected.set(false)
                    session = null
                    _events.emit(WebSocketEvent.Disconnected)
                    
                    retryCount++
                    if (retryCount < maxRetries) {
                        val delay = minOf(1000L * (1 shl retryCount), 30000L)
                        delay(delay)
                    }
                }
            }
        }
    }
    
    private suspend fun parseAndEmitEvent(text: String) {
        try {
            val jsonObject = json.parseToJsonElement(text)
            val map = json.decodeFromString<Map<String, Any?>>(text)
            
            when {
                map.containsKey("chunk") -> {
                    val chunk = map["chunk"]?.toString() ?: ""
                    val done = map["done"] as? Boolean ?: false
                    val sessionId = map["session_id"]?.toString()
                    _events.emit(WebSocketEvent.StreamChunk(chunk, done, sessionId))
                }
                map.containsKey("search_results") -> {
                    @Suppress("UNCHECKED_CAST")
                    val results = map["search_results"] as? List<Map<String, String>> ?: emptyList()
                    _events.emit(WebSocketEvent.SearchResults(results))
                }
                map.containsKey("type") && map["type"] == "activity" -> {
                    val step = map["step"]?.toString() ?: ""
                    val message = map["message"]?.toString() ?: ""
                    _events.emit(WebSocketEvent.Activity(step, message))
                }
                map.containsKey("audio") -> {
                    val audio = map["audio"]?.toString() ?: ""
                    val sentence = map["sentence"]?.toString() ?: ""
                    _events.emit(WebSocketEvent.Audio(audio, sentence))
                }
                map.containsKey("type") && map["type"] == "ping" -> {
                    _events.emit(WebSocketEvent.Ping)
                }
                else -> {
                    _events.emit(WebSocketEvent.Message(text))
                }
            }
        } catch (e: Exception) {
            _events.emit(WebSocketEvent.Message(text))
        }
    }
    
    suspend fun send(message: String) {
        session?.send(Frame.Text(message))
    }
    
    suspend fun sendBinary(data: ByteArray) {
        session?.send(Frame.Binary(true, data))
    }
    
    fun disconnect() {
        connectionJob?.cancel()
        scope.launch {
            session?.close()
            session = null
            isConnected.set(false)
            _events.emit(WebSocketEvent.Disconnected)
        }
    }
    
    fun isConnected(): Boolean = isConnected.get()
}
