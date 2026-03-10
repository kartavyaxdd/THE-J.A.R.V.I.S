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
    @SerialName("session_id") val sessionId: String,
    val deviceId: String,
    val deviceName: String,
    val preview: String = "",
    val messageCount: Int = 0,
    val modified: Double = 0.0,
    val createdAt: Double = 0.0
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
    val session: UsageBucket = UsageBucket(),
    val daily: UsageBucket = UsageBucket(),
    @SerialName("all_time") val allTime: UsageBucket? = null,
    val lifetime: UsageBucket = UsageBucket()
) {
    val sessionTokens: Long
        get() = session.totalTokens

    val lifetimeTokens: Long
        get() = (allTime ?: lifetime).totalTokens

    val sessionCost: Double
        get() = session.costUsd

    val lifetimeCost: Double
        get() = (allTime ?: lifetime).costUsd
}

@Serializable
data class UsageBucket(
    val tokens: Long = 0,
    val requests: Int = 0,
    @SerialName("prompt_tokens") val promptTokens: Long = 0,
    @SerialName("completion_tokens") val completionTokens: Long = 0,
    @SerialName("total_tokens") val totalTokens: Long = 0,
    val cost: Double = 0.0,
    @SerialName("cost_usd") val costUsd: Double = 0.0
)
