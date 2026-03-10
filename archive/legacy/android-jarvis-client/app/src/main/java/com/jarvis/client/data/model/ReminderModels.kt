package com.jarvis.client.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class Reminder(
    val id: String,
    val message: String,
    @SerialName("scheduled_at") val scheduledAt: String,
    val fired: Boolean = false
)

@Serializable
data class CreateReminderRequest(
    val message: String,
    val `when`: String
)

@Serializable
data class Goal(
    val id: String,
    val title: String,
    val description: String? = null,
    val status: String = "active",
    val priority: String = "medium",
    @SerialName("created_at") val createdAt: Double = 0.0,
    val deadline: String? = null,
    val milestones: List<Milestone> = emptyList(),
    val notes: List<GoalNote> = emptyList(),
    val progress: Float = 0f
) {
    val completedMilestones: Int
        get() = milestones.count { it.done }

    val progressFraction: Float
        get() = if (progress > 1f) (progress / 100f).coerceIn(0f, 1f) else progress.coerceIn(0f, 1f)
}

@Serializable
data class Milestone(
    val id: String,
    val title: String,
    val done: Boolean = false,
    @SerialName("completed_at") val completedAt: Double? = null
)

@Serializable
data class GoalNote(
    val text: String = "",
    val timestamp: Double = 0.0
)

@Serializable
data class GoalListResponse(
    val goals: List<Goal> = emptyList()
)

@Serializable
data class CreateGoalRequest(
    val title: String,
    val description: String? = null,
    val priority: String = "medium",
    @SerialName("target_date") val targetDate: String? = null,
    val milestones: List<String> = emptyList()
)

@Serializable
data class UpdateGoalRequest(
    val title: String? = null,
    val description: String? = null,
    val status: String? = null,
    val priority: String? = null,
    @SerialName("target_date") val targetDate: String? = null
)

@Serializable
data class AddNoteRequest(
    val content: String
)
