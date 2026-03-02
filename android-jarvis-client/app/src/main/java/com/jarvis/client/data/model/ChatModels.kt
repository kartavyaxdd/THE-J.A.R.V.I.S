package com.jarvis.client.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class ChatRequest(
    val message: String,
    @SerialName("session_id") val sessionId: String? = null,
    val tts: Boolean = false
)

@Serializable
data class ChatResponse(
    val response: String,
    @SerialName("session_id") val sessionId: String
)

@Serializable
data class AgentRequest(
    val message: String,
    @SerialName("session_id") val sessionId: String? = null,
    val approved: Boolean = false,
    @SerialName("timeout_seconds") val timeoutSeconds: Int = 180,
    @SerialName("notify_on_complete") val notifyOnComplete: Boolean = false,
    val tts: Boolean = false
)

@Serializable
data class AgentResponse(
    val response: String,
    @SerialName("session_id") val sessionId: String,
    val mode: String,
    val command: String = "",
    val execution: Map<String, String> = emptyMap(),
    @SerialName("learned_skill") val learnedSkill: Map<String, String>? = null,
    @SerialName("is_peak") val isPeak: Boolean = false,
    @SerialName("notified_channels") val notifiedChannels: List<String> = emptyList()
)

@Serializable
data class HealthResponse(
    val status: String,
    @SerialName("vector_store") val vectorStore: Boolean,
    @SerialName("groq_service") val groqService: Boolean,
    @SerialName("realtime_service") val realtimeService: Boolean,
    @SerialName("chat_service") val chatService: Boolean,
    @SerialName("automation_service") val automationService: Boolean,
    @SerialName("notification_service") val notificationService: Boolean,
    @SerialName("skill_service") val skillService: Boolean,
    @SerialName("agent_service") val agentService: Boolean,
    @SerialName("voice_service") val voiceService: Boolean,
    @SerialName("screen_service") val screenService: Boolean
)

@Serializable
data class AuthStatusResponse(
    val required: Boolean
)

@Serializable
data class LoginRequest(
    val pin: String
)

@Serializable
data class LoginResponse(
    val ok: Boolean,
    val token: String? = null,
    val error: String? = null
)

@Serializable
data class AuthVerifyResponse(
    val valid: Boolean
)

@Serializable
data class CrossDeviceRequest(
    val code: String
)

@Serializable
data class CrossDeviceResponse(
    val ok: Boolean,
    val token: String? = null,
    val locked: Boolean = false,
    val error: String? = null
)

@Serializable
data class CrossDeviceStatusResponse(
    val locked: Boolean
)
