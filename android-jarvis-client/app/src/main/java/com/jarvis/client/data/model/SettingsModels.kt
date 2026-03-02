package com.jarvis.client.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class SettingsResponse(
    val settings: Settings,
    val schema: Map<String, SettingSchema>
)

@Serializable
data class Settings(
    @SerialName("tts_voice") val ttsVoice: String = "en-US-AndrewMultilingualNeural",
    @SerialName("primary_model") val primaryModel: String = "llama-3.3-70b-versatile",
    @SerialName("fast_model") val fastModel: String = "llama-3.1-8b-instant"
)

@Serializable
data class SettingSchema(
    val type: String,
    val options: List<String>? = null,
    val default: String? = null
)

@Serializable
data class ChatSession(
    val id: String,
    @SerialName("device_id") val deviceId: String,
    @SerialName("device_name") val deviceName: String,
    @SerialName("last_message_at") val lastMessageAt: String,
    @SerialName("message_count") val messageCount: Int,
    val preview: String
)

@Serializable
data class ChatHistory(
    val messages: List<ChatHistoryMessage>,
    @SerialName("session_id") val sessionId: String
)

@Serializable
data class ChatHistoryMessage(
    val role: String,
    val content: String,
    val timestamp: String? = null
)

@Serializable
data class VoiceStatusResponse(
    val active: Boolean,
    val state: String,
    val listening: Boolean,
    val speaking: Boolean
)

@Serializable
data class UsageStats(
    @SerialName("session_tokens") val sessionTokens: Long,
    @SerialName("lifetime_tokens") val lifetimeTokens: Long,
    @SerialName("session_cost") val sessionCost: Double,
    @SerialName("lifetime_cost") val lifetimeCost: Double
)
