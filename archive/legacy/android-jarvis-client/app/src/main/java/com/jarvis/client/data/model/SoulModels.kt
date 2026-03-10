package com.jarvis.client.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class SoulStateResponse(
    @SerialName("current_mood") val currentMood: String = "neutral",
    @SerialName("mood_intensity") val moodIntensity: Float = 0.5f,
    @SerialName("personality_traits") val personalityTraits: Map<String, Float> = emptyMap(),
    @SerialName("relationship_level") val relationshipLevel: String = "brand_new",
    @SerialName("relationship_depth") val relationshipDepth: Float = 0.05f,
    @SerialName("total_interactions") val totalInteractions: Int = 0,
    @SerialName("messages_today") val messagesToday: Int = 0
)

@Serializable
data class LearningJournalResponse(
    @SerialName("total_facts") val totalFacts: Int = 0,
    val categories: Map<String, Int> = emptyMap(),
    @SerialName("recent_learnings") val recentLearnings: List<Map<String, String>> = emptyList()
)

@Serializable
data class IntrospectionResponse(
    @SerialName("current_state") val currentState: Map<String, String> = emptyMap(),
    @SerialName("recent_reflections") val recentReflections: List<String> = emptyList(),
    @SerialName("total_reflections") val totalReflections: Int = 0
)
