package com.jarvis.client.data.api

import com.jarvis.client.data.local.PreferencesManager
import com.jarvis.client.data.model.DesktopControlAction
import com.jarvis.client.data.model.DesktopActiveWindow
import com.jarvis.client.data.model.DesktopSnapshot
import com.jarvis.client.data.model.DesktopSnapshotMeta
import io.ktor.client.HttpClient
import io.ktor.client.engine.cio.CIO
import io.ktor.client.plugins.websocket.*
import io.ktor.client.request.header
import io.ktor.http.URLProtocol
import io.ktor.websocket.*
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.launch
import org.json.JSONObject
import javax.inject.Inject
import javax.inject.Singleton

sealed class DesktopControlEvent {
    data class Connecting(val attempt: Int) : DesktopControlEvent()
    object Connected : DesktopControlEvent()
    object Disconnected : DesktopControlEvent()
    data class Ready(val sessionId: String, val trustedUntil: Double?) : DesktopControlEvent()
    data class Snapshot(val snapshot: DesktopSnapshot) : DesktopControlEvent()
    data class ControlResult(val status: String, val action: String, val error: String = "") : DesktopControlEvent()
    data class Info(val message: String) : DesktopControlEvent()
    data class Error(val message: String) : DesktopControlEvent()
}

@Singleton
class DesktopControlManager @Inject constructor(
    private val preferencesManager: PreferencesManager
) {
    private val client = HttpClient(CIO) {
        install(WebSockets) {
            pingInterval = 30_000
        }
    }
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private var session: DefaultClientWebSocketSession? = null
    private var connectionJob: kotlinx.coroutines.Job? = null
    private var targetSessionId: String? = null
    private var targetBaseUrl: String? = null
    private var targetAuthToken: String? = null
    private var targetRemoteToken: String? = null
    private var shouldReconnect = false
    private val _events = MutableSharedFlow<DesktopControlEvent>(extraBufferCapacity = 32)
    val events: SharedFlow<DesktopControlEvent> = _events.asSharedFlow()

    fun connect(sessionId: String, baseUrl: String? = null, authToken: String? = null, remoteToken: String? = null) {
        val targetChanged =
            targetSessionId != sessionId ||
                targetBaseUrl != baseUrl ||
                targetAuthToken != authToken ||
                targetRemoteToken != remoteToken

        targetSessionId = sessionId
        targetBaseUrl = baseUrl
        targetAuthToken = authToken
        targetRemoteToken = remoteToken
        shouldReconnect = true

        if (targetChanged && (connectionJob?.isActive == true || session != null)) {
            disconnectInternal(allowReconnect = false)
        }

        if (connectionJob?.isActive == true || session != null) {
            return
        }

        connectionJob = scope.launch {
            connectInternal(attempt = 0)
        }
    }

    private suspend fun connectInternal(attempt: Int) {
        val sessionId = targetSessionId ?: return
        val wsBase = (targetBaseUrl ?: preferencesManager.currentBaseUrl)
            .replace("https://", "wss://")
            .replace("http://", "ws://")
            .removeSuffix("/")
        val token = targetAuthToken ?: preferencesManager.currentAuthToken
        val controlToken = targetRemoteToken ?: preferencesManager.currentRemoteControlToken

        try {
            _events.emit(DesktopControlEvent.Connecting(attempt + 1))
            session = client.webSocketSession {
                url {
                    protocol = if (wsBase.startsWith("wss://")) URLProtocol.WSS else URLProtocol.WS
                    val normalized = wsBase.removePrefix("wss://").removePrefix("ws://")
                    val slashIndex = normalized.indexOf('/')
                    val hostPort = if (slashIndex >= 0) normalized.substring(0, slashIndex) else normalized
                    val basePath = if (slashIndex >= 0) normalized.substring(slashIndex) else ""
                    val hostParts = hostPort.split(':', limit = 2)
                    host = hostParts[0]
                    port = hostParts.getOrNull(1)?.toIntOrNull()
                        ?: if (protocol == URLProtocol.WSS) 443 else 80
                    val existingPathSegments = basePath.removePrefix("/").split('/').filter { it.isNotBlank() }
                    val resolvedPathSegments = if (
                        existingPathSegments.size >= 3 &&
                        existingPathSegments[existingPathSegments.size - 3] == "desktop" &&
                        existingPathSegments[existingPathSegments.size - 2] == "control"
                    ) {
                        existingPathSegments
                    } else {
                        existingPathSegments + listOf("desktop", "control", sessionId)
                    }
                    pathSegments = resolvedPathSegments
                }
                header("ngrok-skip-browser-warning", "true")
                header("X-Device-Id", preferencesManager.currentDeviceId)
                header("X-Device-Name", "Android")
                if (!token.isNullOrBlank()) {
                    header("X-Auth-Token", token)
                    header("Authorization", "Bearer $token")
                }
                if (!controlToken.isNullOrBlank()) {
                    header("X-Remote-Control-Token", controlToken)
                }
            }
            _events.emit(DesktopControlEvent.Connected)
            session?.incoming?.let { incoming ->
                for (frame in incoming) {
                    if (frame is Frame.Text) {
                        parseAndEmit(frame.readText())
                    }
                }
            }
        } catch (error: Exception) {
            _events.emit(DesktopControlEvent.Error(error.message ?: "Desktop control connection failed"))
        } finally {
            session = null
            connectionJob = null
            _events.emit(DesktopControlEvent.Disconnected)
            if (shouldReconnect && attempt < 2 && !targetSessionId.isNullOrBlank()) {
                kotlinx.coroutines.delay(1200L * (attempt + 1))
                connectInternal(attempt + 1)
            }
        }
    }

    fun requestSnapshot(detailLevel: String = "brief", includeImage: Boolean = true) {
        sendJson(
            JSONObject()
                .put("type", "snapshot_request")
                .put("detail_level", detailLevel)
                .put("include_image", includeImage)
                .toString()
        )
    }

    fun sendAction(action: DesktopControlAction) {
        val payload = JSONObject()
            .put("type", "control")
            .put("payload", JSONObject().apply {
                put("action", action.action)
                action.x?.let { put("x", it.toDouble()) }
                action.y?.let { put("y", it.toDouble()) }
                action.delta?.let { put("delta", it) }
                action.text?.let { put("text", it) }
                action.key?.let { put("key", it) }
                if (action.keys.isNotEmpty()) {
                    put("keys", org.json.JSONArray(action.keys))
                }
            })
        sendJson(payload.toString())
    }

    fun lockSession() {
        sendJson("""{"type":"lock"}""")
    }

    fun disconnect() {
        shouldReconnect = false
        disconnectInternal(allowReconnect = false)
    }

    private fun sendJson(payload: String) {
        scope.launch {
            if (session == null) {
                _events.emit(DesktopControlEvent.Error("Desktop relay is not connected"))
                return@launch
            }
            val error = runCatching {
                session?.send(Frame.Text(payload))
            }.exceptionOrNull()
            if (error != null) {
                _events.emit(DesktopControlEvent.Error(error.message ?: "Desktop control send failed"))
            }
        }
    }

    private fun disconnectInternal(allowReconnect: Boolean) {
        shouldReconnect = allowReconnect
        val existingSession = session
        session = null
        connectionJob?.cancel()
        connectionJob = null
        scope.launch {
            runCatching { existingSession?.close() }
        }
    }

    private suspend fun parseAndEmit(text: String) {
        val error = runCatching {
            val payload = JSONObject(text)
            when (payload.optString("type")) {
                "ready" -> {
                    _events.emit(
                        DesktopControlEvent.Ready(
                            sessionId = payload.optString("session_id"),
                            trustedUntil = payload.optDouble("trusted_until").takeIf { !it.isNaN() && it > 0.0 }
                        )
                    )
                }
                "snapshot" -> {
                    val activeWindowJson = payload.optJSONObject("active_window")
                    val metaJson = payload.optJSONObject("meta")
                    val snapshot = DesktopSnapshot(
                        capturedAt = payload.optString("captured_at").takeIf { it.isNotBlank() },
                        screenshotPath = payload.optString("screenshot_path"),
                        imageBase64 = payload.optString("image_base64"),
                        summary = payload.optString("summary"),
                        activeWindow = DesktopActiveWindow(
                            process = activeWindowJson?.optString("process").orEmpty(),
                            title = activeWindowJson?.optString("title").orEmpty()
                        ),
                        meta = DesktopSnapshotMeta(
                            width = metaJson?.optInt("width")?.takeIf { it > 0 },
                            height = metaJson?.optInt("height")?.takeIf { it > 0 },
                            displayCount = metaJson?.optInt("display_count")?.takeIf { it > 0 }
                        )
                    )
                    _events.emit(DesktopControlEvent.Snapshot(snapshot))
                }
                "control_result" -> {
                    _events.emit(
                        DesktopControlEvent.ControlResult(
                            status = payload.optString("status"),
                            action = payload.optString("action"),
                            error = payload.optString("error")
                        )
                    )
                }
                "locked" -> {
                    _events.emit(DesktopControlEvent.Info("Desktop session locked"))
                }
                "error" -> _events.emit(DesktopControlEvent.Error(payload.optString("message", "Desktop control error")))
                "pong" -> Unit
                else -> _events.emit(
                    DesktopControlEvent.Info(
                        payload.optString("message").ifBlank { text }
                    )
                )
            }
        }
        if (error.isFailure) {
            _events.emit(
                DesktopControlEvent.Error(
                    error.exceptionOrNull()?.message ?: "Could not parse desktop control event"
                )
            )
        }
    }
}
