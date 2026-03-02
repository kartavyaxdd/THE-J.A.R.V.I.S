package com.jarvis.client.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.jarvis.client.ui.components.GlassCard
import com.jarvis.client.ui.theme.*
import com.jarvis.client.ui.viewmodel.ActivityViewModel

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
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            // System Health
            item {
                Text(
                    text = "System Health",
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
                            label = "Chat Service",
                            isHealthy = uiState.healthStatus?.chatService == true,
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
                            label = "WebSocket",
                            isHealthy = uiState.isWebSocketConnected,
                            isLoading = false
                        )
                    }
                }
            }
            
            // Soul State
            item {
                Text(
                    text = "Soul State",
                    style = MaterialTheme.typography.titleMedium,
                    color = TextPrimary,
                    modifier = Modifier.padding(top = 8.dp)
                )
            }
            
            item {
                GlassCard {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        if (uiState.soulState != null) {
                            val soul = uiState.soulState!!
                            
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Column {
                                    Text(
                                        text = "Current Mood",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = TextTertiary
                                    )
                                    Text(
                                        text = soul.currentMood.replaceFirstChar { it.uppercase() },
                                        style = MaterialTheme.typography.titleMedium,
                                        color = getMoodColor(soul.currentMood)
                                    )
                                }
                                
                                Column(horizontalAlignment = Alignment.End) {
                                    Text(
                                        text = "Relationship",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = TextTertiary
                                    )
                                    Text(
                                        text = soul.relationshipLevel.replace("_", " ").replaceFirstChar { it.uppercase() },
                                        style = MaterialTheme.typography.titleMedium,
                                        color = PrimaryPurple
                                    )
                                }
                            }
                            
                            Divider(color = GlassBorder)
                            
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceEvenly
                            ) {
                                StatItem(
                                    label = "Interactions",
                                    value = soul.totalInteractions.toString()
                                )
                                StatItem(
                                    label = "Today",
                                    value = soul.messagesToday.toString()
                                )
                                StatItem(
                                    label = "Depth",
                                    value = "${(soul.relationshipDepth * 100).toInt()}%"
                                )
                            }
                        } else {
                            CircularProgressIndicator(
                                modifier = Modifier.align(Alignment.CenterHorizontally),
                                color = PrimaryPurple
                            )
                        }
                    }
                }
            }
            
            // Usage Stats
            item {
                Text(
                    text = "Usage Statistics",
                    style = MaterialTheme.typography.titleMedium,
                    color = TextPrimary,
                    modifier = Modifier.padding(top = 8.dp)
                )
            }
            
            item {
                GlassCard {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        if (uiState.usageStats != null) {
                            val stats = uiState.usageStats!!
                            
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceEvenly
                            ) {
                                StatItem(
                                    label = "Session Tokens",
                                    value = formatNumber(stats.sessionTokens)
                                )
                                StatItem(
                                    label = "Lifetime Tokens",
                                    value = formatNumber(stats.lifetimeTokens)
                                )
                            }
                            
                            Divider(color = GlassBorder)
                            
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceEvenly
                            ) {
                                StatItem(
                                    label = "Session Cost",
                                    value = "$${String.format("%.4f", stats.sessionCost)}"
                                )
                                StatItem(
                                    label = "Lifetime Cost",
                                    value = "$${String.format("%.2f", stats.lifetimeCost)}"
                                )
                            }
                        } else {
                            CircularProgressIndicator(
                                modifier = Modifier.align(Alignment.CenterHorizontally),
                                color = PrimaryPurple
                            )
                        }
                    }
                }
            }
            
            // Active Goals
            if (uiState.goals.isNotEmpty()) {
                item {
                    Text(
                        text = "Active Goals",
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary,
                        modifier = Modifier.padding(top = 8.dp)
                    )
                }
                
                items(uiState.goals.take(3)) { goal ->
                    GlassCard {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(16.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = goal.title,
                                    style = MaterialTheme.typography.titleSmall,
                                    color = TextPrimary
                                )
                                Text(
                                    text = "${goal.milestones.count { it.completed }}/${goal.milestones.size} milestones",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = TextTertiary
                                )
                            }
                            
                            CircularProgressIndicator(
                                progress = { goal.progress },
                                modifier = Modifier.size(40.dp),
                                color = TealSuccess,
                                trackColor = GlassWhite,
                                strokeWidth = 4.dp
                            )
                        }
                    }
                }
            }
            
            // Pending Reminders
            if (uiState.reminders.isNotEmpty()) {
                item {
                    Text(
                        text = "Upcoming Reminders",
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary,
                        modifier = Modifier.padding(top = 8.dp)
                    )
                }
                
                items(uiState.reminders.take(3)) { reminder ->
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
                                modifier = Modifier.size(24.dp)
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
            CircularProgressIndicator(
                modifier = Modifier.size(16.dp),
                strokeWidth = 2.dp,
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

@Composable
fun StatItem(label: String, value: String) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(
            text = value,
            style = MaterialTheme.typography.titleLarge,
            color = TextPrimary
        )
        Text(
            text = label,
            style = MaterialTheme.typography.labelSmall,
            color = TextTertiary
        )
    }
}

fun getMoodColor(mood: String): androidx.compose.ui.graphics.Color {
    return when (mood.lowercase()) {
        "happy", "joyful", "excited" -> TealSuccess
        "calm", "peaceful", "neutral" -> CyanAccent
        "curious", "interested" -> PrimaryPurple
        "tired", "bored" -> TextSecondary
        "concerned", "worried" -> AmberWarning
        else -> TextPrimary
    }
}

fun formatNumber(number: Long): String {
    return when {
        number >= 1_000_000 -> "${number / 1_000_000}M"
        number >= 1_000 -> "${number / 1_000}K"
        else -> number.toString()
    }
}
