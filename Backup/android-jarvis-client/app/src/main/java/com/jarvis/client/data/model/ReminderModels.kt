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
    @SerialName("created_at") val createdAt: String,
    @SerialName("target_date") val targetDate: String? = null,
    val milestones: List<Milestone> = emptyList(),
    val notes: List<GoalNote> = emptyList(),
    val progress: Float = 0f
)

@Serializable
data class Milestone(
    val id: String,
    val title: String,
    val completed: Boolean = false,
    @SerialName("completed_at") val completedAt: String? = null
)

@Serializable
data class GoalNote(
    val id: String,
    val content: String,
    @SerialName("created_at") val createdAt: String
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
