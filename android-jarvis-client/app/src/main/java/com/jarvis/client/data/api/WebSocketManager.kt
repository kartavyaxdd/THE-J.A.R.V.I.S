package com.jarvis.client.data.api

import com.jarvis.client.data.local.PreferencesManager
import io.ktor.client.*
import io.ktor.client.engine.cio.*
import io.ktor.client.request.header
import io.ktor.http.URLProtocol
import io.ktor.client.plugins.websocket.*
import io.ktor.websocket.*
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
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
class WebSocketManager @Inject constructor(
    private val preferencesManager: PreferencesManager
) {

    private val client = HttpClient(CIO) {
        install(WebSockets) {
            pingInterval = 30_000
        }
    }

    private var session: DefaultClientWebSocketSession? = null
    private val _events = MutableSharedFlow<WebSocketEvent>()
    val events: SharedFlow<WebSocketEvent> = _events.asSharedFlow()
    private val _connectionState = MutableStateFlow(false)
    val connectionState: StateFlow<Boolean> = _connectionState.asStateFlow()

    private val isConnected = AtomicBoolean(false)
    private var connectionJob: Job? = null
    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())

    private val json = Json {
        ignoreUnknownKeys = true
        isLenient = true
    }

    fun connect(baseUrl: String? = null, authToken: String? = null) {
        if (isConnected.get()) return

        val wsUrl = (baseUrl ?: preferencesManager.currentBaseUrl)
            .replace("https://", "wss://")
            .replace("http://", "ws://")
            .removeSuffix("/")
        val token = authToken ?: preferencesManager.currentAuthToken
        val deviceId = preferencesManager.currentDeviceId

        connectionJob = scope.launch {
            var retryCount = 0
            val maxRetries = 5

            while (isActive && retryCount < maxRetries) {
                try {
                    session = client.webSocketSession {
                        url {
                            protocol = if (wsUrl.startsWith("wss://")) URLProtocol.WSS else URLProtocol.WS
                            val normalized = wsUrl.removePrefix("wss://").removePrefix("ws://")
                            val slashIndex = normalized.indexOf('/')
                            val hostPort = if (slashIndex >= 0) normalized.substring(0, slashIndex) else normalized
                            val basePath = if (slashIndex >= 0) normalized.substring(slashIndex) else ""
                            val hostParts = hostPort.split(':', limit = 2)
                            host = hostParts[0]
                            port = hostParts.getOrNull(1)?.toIntOrNull()
                                ?: if (protocol == URLProtocol.WSS) 443 else 80
                            val resolvedPathSegments = (basePath.removePrefix("/").split('/')
                                .filter { it.isNotBlank() } + "voice" + "call")
                            pathSegments = resolvedPathSegments
                        }
                        header("ngrok-skip-browser-warning", "true")
                        header("X-Device-Id", deviceId)
                        header("X-Device-Name", "Android")
                        if (!token.isNullOrBlank()) {
                            header("X-Auth-Token", token)
                            header("Authorization", "Bearer $token")
                        }
                    }

                    isConnected.set(true)
                    _connectionState.value = true
                    _events.emit(WebSocketEvent.Connected)
                    retryCount = 0

                    session?.let { activeSession ->
                        for (frame in activeSession.incoming) {
                            when (frame) {
                                is Frame.Text -> {
                                    parseAndEmitEvent(frame.readText())
                                }
                                is Frame.Ping -> {
                                    activeSession.send(Frame.Pong(frame.data))
                                }
                                is Frame.Close -> {
                                    break
                                }
                                else -> {}
                            }
                        }
                    }

                } catch (e: Exception) {
                    isConnected.set(false)
                    _connectionState.value = false
                    session = null
                    _events.emit(WebSocketEvent.Disconnected)

                    retryCount++
                    if (retryCount < maxRetries) {
                        val backoff = minOf(1000L * (1 shl retryCount), 30_000L)
                        delay(backoff)
                    }
                }
            }
        }
    }

    private suspend fun parseAndEmitEvent(text: String) {
        try {
            val payload = json.parseToJsonElement(text).jsonObject
            val eventType = payload["type"]?.toString()?.trim('"')

            when {
                payload.containsKey("chunk") -> {
                    val chunk = payload["chunk"]?.toString()?.trim('"').orEmpty()
                    val done = payload["done"]?.toString()?.toBoolean() ?: false
                    val sessionId = payload["session_id"]?.toString()?.trim('"')
                    _events.emit(WebSocketEvent.StreamChunk(chunk, done, sessionId))
                }
                payload.containsKey("search_results") -> {
                    val results = payload["search_results"]?.jsonArray?.mapNotNull { item ->
                        item as? kotlinx.serialization.json.JsonObject
                    }?.map { item ->
                        item.mapValues { entry -> entry.value.toString().trim('"') }
                    } ?: emptyList()
                    _events.emit(WebSocketEvent.SearchResults(results))
                }
                eventType == "activity" -> {
                    val step = payload["step"]?.toString()?.trim('"').orEmpty()
                    val message = payload["message"]?.toString()?.trim('"').orEmpty()
                    _events.emit(WebSocketEvent.Activity(step, message))
                }
                payload.containsKey("audio") -> {
                    val audio = payload["audio"]?.toString()?.trim('"').orEmpty()
                    val sentence = payload["sentence"]?.toString()?.trim('"').orEmpty()
                    _events.emit(WebSocketEvent.Audio(audio, sentence))
                }
                eventType == "error" -> {
                    val message = payload["message"]?.toString()?.trim('"') ?: "WebSocket error"
                    _events.emit(WebSocketEvent.Error(message))
                }
                eventType == "ping" -> {
                    _events.emit(WebSocketEvent.Ping)
                }
                else -> {
                    _events.emit(WebSocketEvent.Message(text))
                }
            }
        } catch (_: Exception) {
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
            _connectionState.value = false
            _events.emit(WebSocketEvent.Disconnected)
        }
    }

    fun isConnected(): Boolean = isConnected.get()
}
