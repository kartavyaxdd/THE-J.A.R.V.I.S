package com.jarvis.client.data.model

data class DesktopTrustStatus(
    val active: Boolean = false,
    val trusted: Boolean = false,
    val sessionId: String = "",
    val trustedUntil: Double? = null,
    val secondsRemaining: Int = 0,
    val deviceName: String = ""
)

data class DesktopTrustUnlockResponse(
    val sessionId: String,
    val remoteControlToken: String,
    val trustedUntil: Double,
    val secondsRemaining: Int,
    val deviceName: String,
    val mode: String = "trusted"
)

data class IceServerConfig(
    val urls: List<String> = emptyList()
)

data class DesktopWatchSessionRequest(
    val mode: String = "webrtc"
)

data class DesktopWatchSessionResponse(
    val sessionId: String,
    val remoteControlToken: String,
    val trustedUntil: Double,
    val secondsRemaining: Int,
    val mode: String,
    val signalingUrl: String,
    val controlUrl: String,
    val snapshotUrl: String,
    val fallbackMode: String = "snapshot",
    val iceServers: List<IceServerConfig> = emptyList()
)

data class DesktopSnapshot(
    val capturedAt: String? = null,
    val screenshotPath: String = "",
    val imageBase64: String = "",
    val summary: String = "",
    val activeWindow: DesktopActiveWindow = DesktopActiveWindow(),
    val meta: DesktopSnapshotMeta = DesktopSnapshotMeta()
)

data class DesktopActiveWindow(
    val process: String = "",
    val title: String = ""
)

data class DesktopSnapshotMeta(
    val width: Int? = null,
    val height: Int? = null,
    val displayCount: Int? = null
)

data class DesktopAgentExecuteRequest(
    val command: String,
    val sessionId: String? = null,
    val includeSnapshot: Boolean = true
)

data class DesktopAgentExecuteResponse(
    val status: String,
    val response: String,
    val sessionId: String,
    val execution: Map<String, Any?> = emptyMap(),
    val beforeSnapshot: DesktopSnapshot? = null,
    val afterSnapshot: DesktopSnapshot? = null,
    val liveSessionHint: String? = null
)

data class DesktopControlAction(
    val action: String,
    val x: Float? = null,
    val y: Float? = null,
    val delta: Int? = null,
    val text: String? = null,
    val key: String? = null,
    val keys: List<String> = emptyList()
)
