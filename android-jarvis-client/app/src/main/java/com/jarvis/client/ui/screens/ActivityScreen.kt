package com.jarvis.client.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Alarm
import androidx.compose.material.icons.filled.CloudQueue
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Schedule
import androidx.compose.material.icons.filled.SyncProblem
import androidx.compose.material3.Divider
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.jarvis.client.data.activity.ActivityFeedEntry
import com.jarvis.client.data.activity.ActivityFeedStatus
import com.jarvis.client.data.local.PendingMessageEntity
import com.jarvis.client.data.model.ChatSession
import com.jarvis.client.ui.components.GlassCard
import com.jarvis.client.ui.theme.AmberWarning
import com.jarvis.client.ui.theme.CyanAccent
import com.jarvis.client.ui.theme.DeepBlack
import com.jarvis.client.ui.theme.ErrorRed
import com.jarvis.client.ui.theme.GlassBorder
import com.jarvis.client.ui.theme.PrimaryPurple
import com.jarvis.client.ui.theme.SurfaceDark
import com.jarvis.client.ui.theme.TealSuccess
import com.jarvis.client.ui.theme.TextPrimary
import com.jarvis.client.ui.theme.TextSecondary
import com.jarvis.client.ui.theme.TextTertiary
import com.jarvis.client.ui.viewmodel.ActivityViewModel
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ActivityScreen(
    viewModel: ActivityViewModel = hiltViewModel()
) {
    val uiState by viewModel.uiState.collectAsState()

    LaunchedEffect(Unit) {
        viewModel.refresh()
    }

    Scaffold(
        containerColor = DeepBlack,
        topBar = {
            TopAppBar(
                title = { Text("Activity & Monitoring", color = TextPrimary) },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = SurfaceDark
                ),
                actions = {
                    IconButton(onClick = { viewModel.refresh() }) {
                        Icon(
                            imageVector = Icons.Default.Refresh,
                            contentDescription = "Refresh",
                            tint = TextSecondary
                        )
                    }
                }
            )
        }
    ) { paddingValues ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues),
            contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            item {
                Text(
                    text = "Overview",
                    style = MaterialTheme.typography.titleMedium,
                    color = TextPrimary
                )
            }

            item {
                GlassCard {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        HealthIndicator(
                            label = "API Status",
                            isHealthy = uiState.healthStatus?.status == "healthy",
                            isLoading = uiState.isLoading
                        )
                        HealthIndicator(
                            label = "Agent Service",
                            isHealthy = uiState.healthStatus?.agentService == true,
                            isLoading = uiState.isLoading
                        )
                        HealthIndicator(
                            label = "Voice Service",
                            isHealthy = uiState.healthStatus?.voiceService == true,
                            isLoading = uiState.isLoading
                        )
                        HealthIndicator(
                            label = "Realtime Socket",
                            isHealthy = uiState.isWebSocketConnected,
                            isLoading = false
                        )
                        if (!uiState.error.isNullOrBlank()) {
                            Divider(color = GlassBorder)
                            Text(
                                text = uiState.error!!,
                                style = MaterialTheme.typography.bodySmall,
                                color = AmberWarning
                            )
                        }
                    }
                }
            }

            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    SummaryCard(
                        modifier = Modifier.weight(1f),
                        title = "Queue",
                        value = uiState.pendingMessages.size.toString(),
                        hint = "Pending retries"
                    )
                    SummaryCard(
                        modifier = Modifier.weight(1f),
                        title = "Sessions",
                        value = uiState.recentSessions.size.toString(),
                        hint = "Recent chats"
                    )
                    SummaryCard(
                        modifier = Modifier.weight(1f),
                        title = "Goals",
                        value = uiState.goals.size.toString(),
                        hint = "Active now"
                    )
                }
            }

            item {
                SectionTitle("Live Activity")
            }

            if (uiState.recentActivity.isEmpty()) {
                item {
                    EmptyPanel("No recent activity yet.")
                }
            } else {
                items(uiState.recentActivity, key = { it.id }) { entry ->
                    ActivityEntryCard(entry)
                }
            }

            item {
                SectionTitle("Pending Queue")
            }

            if (uiState.pendingMessages.isEmpty()) {
                item {
                    EmptyPanel("No queued messages.")
                }
            } else {
                items(uiState.pendingMessages, key = { it.id }) { pending ->
                    PendingQueueCard(pending)
                }
            }

            if (uiState.recentSessions.isNotEmpty()) {
                item {
                    SectionTitle("Recent Sessions")
                }

                items(uiState.recentSessions, key = { it.sessionId }) { session ->
                    SessionSummaryCard(session)
                }
            }

            if (uiState.reminders.isNotEmpty()) {
                item {
                    SectionTitle("Upcoming Reminders")
                }

                items(uiState.reminders, key = { it.id }) { reminder ->
                    GlassCard {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(16.dp),
                            horizontalArrangement = Arrangement.spacedBy(12.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Icon(
                                imageVector = Icons.Default.Alarm,
                                contentDescription = null,
                                tint = AmberWarning,
                                modifier = Modifier.size(22.dp)
                            )
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = reminder.message,
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = TextPrimary
                                )
                                Text(
                                    text = reminder.scheduledAt,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = TextTertiary
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SectionTitle(text: String) {
    Text(
        text = text,
        style = MaterialTheme.typography.titleMedium,
        color = TextPrimary
    )
}

@Composable
private fun SummaryCard(
    modifier: Modifier = Modifier,
    title: String,
    value: String,
    hint: String
) {
    GlassCard(modifier = modifier) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.labelMedium,
                color = TextTertiary
            )
            Text(
                text = value,
                style = MaterialTheme.typography.headlineSmall,
                color = TextPrimary
            )
            Text(
                text = hint,
                style = MaterialTheme.typography.bodySmall,
                color = TextSecondary
            )
        }
    }
}

@Composable
private fun ActivityEntryCard(entry: ActivityFeedEntry) {
    val color = when (entry.status) {
        ActivityFeedStatus.SUCCESS -> TealSuccess
        ActivityFeedStatus.WARNING -> AmberWarning
        ActivityFeedStatus.ERROR -> ErrorRed
        ActivityFeedStatus.INFO -> CyanAccent
    }
    GlassCard {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.Top
        ) {
            Box(
                modifier = Modifier
                    .padding(top = 4.dp)
                    .size(10.dp)
                    .clip(CircleShape)
                    .background(color)
            )
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = entry.title,
                        style = MaterialTheme.typography.bodyLarge,
                        color = TextPrimary
                    )
                    Text(
                        text = formatRelativeTime(entry.timestamp),
                        style = MaterialTheme.typography.labelSmall,
                        color = TextTertiary
                    )
                }
                Text(
                    text = entry.source.uppercase(Locale.getDefault()),
                    style = MaterialTheme.typography.labelSmall,
                    color = color
                )
                if (entry.detail.isNotBlank()) {
                    Text(
                        text = entry.detail,
                        style = MaterialTheme.typography.bodySmall,
                        color = TextSecondary
                    )
                }
            }
        }
    }
}

@Composable
private fun PendingQueueCard(message: PendingMessageEntity) {
    GlassCard {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.Top
        ) {
            Icon(
                imageVector = if (message.isRealtime) Icons.Default.SyncProblem else Icons.Default.CloudQueue,
                contentDescription = null,
                tint = AmberWarning,
                modifier = Modifier.size(20.dp)
            )
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                    text = message.message,
                    style = MaterialTheme.typography.bodyMedium,
                    color = TextPrimary
                )
                Text(
                    text = "Retries: ${message.retryCount} • ${if (message.isRealtime) "Agent mode" else "Chat mode"}",
                    style = MaterialTheme.typography.bodySmall,
                    color = TextTertiary
                )
            }
        }
    }
}

@Composable
private fun SessionSummaryCard(session: ChatSession) {
    GlassCard {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.Top
        ) {
            Icon(
                imageVector = Icons.Default.History,
                contentDescription = null,
                tint = PrimaryPurple,
                modifier = Modifier.size(20.dp)
            )
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                    text = session.preview.takeIf { it.isNotBlank() } ?: "Untitled session",
                    style = MaterialTheme.typography.bodyLarge,
                    color = TextPrimary,
                    maxLines = 2
                )
                Text(
                    text = "${session.messageCount} messages • ${session.deviceName}",
                    style = MaterialTheme.typography.bodySmall,
                    color = TextTertiary
                )
                Text(
                    text = "Updated ${formatEpochSeconds(session.modified)}",
                    style = MaterialTheme.typography.bodySmall,
                    color = TextSecondary
                )
            }
        }
    }
}

@Composable
private fun EmptyPanel(message: String) {
    GlassCard {
        Text(
            text = message,
            modifier = Modifier.padding(16.dp),
            style = MaterialTheme.typography.bodyMedium,
            color = TextSecondary
        )
    }
}

@Composable
fun HealthIndicator(
    label: String,
    isHealthy: Boolean,
    isLoading: Boolean
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.bodyMedium,
            color = TextSecondary
        )

        if (isLoading) {
            Text(
                text = "Checking",
                style = MaterialTheme.typography.labelSmall,
                color = PrimaryPurple
            )
        } else {
            Row(
                horizontalArrangement = Arrangement.spacedBy(4.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Box(
                    modifier = Modifier
                        .size(8.dp)
                        .clip(CircleShape)
                        .background(if (isHealthy) TealSuccess else ErrorRed)
                )
                Text(
                    text = if (isHealthy) "Online" else "Offline",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (isHealthy) TealSuccess else ErrorRed
                )
            }
        }
    }
}

private fun formatRelativeTime(timestamp: Long): String {
    val deltaMs = System.currentTimeMillis() - timestamp
    val deltaMinutes = deltaMs / 60_000
    return when {
        deltaMinutes < 1 -> "just now"
        deltaMinutes < 60 -> "${deltaMinutes}m ago"
        deltaMinutes < 1_440 -> "${deltaMinutes / 60}h ago"
        else -> "${deltaMinutes / 1_440}d ago"
    }
}

private fun formatEpochSeconds(seconds: Double): String {
    if (seconds <= 0.0) return "recently"
    val date = Date((seconds * 1000).toLong())
    return SimpleDateFormat("dd MMM, HH:mm", Locale.getDefault()).format(date)
}

fun getMoodColor(mood: String): Color {
    return when (mood.lowercase()) {
        "happy", "joyful", "excited" -> TealSuccess
        "calm", "peaceful", "neutral" -> CyanAccent
        "curious", "interested" -> PrimaryPurple
        "tired", "bored" -> TextSecondary
        "concerned", "worried" -> AmberWarning
        else -> TextPrimary
    }
}
