package com.jarvis.client.ui.screens

import android.graphics.BitmapFactory
import android.util.Base64
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Alarm
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.CloudQueue
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Psychology
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Schedule
import androidx.compose.material.icons.filled.Security
import androidx.compose.material.icons.filled.SyncProblem
import androidx.compose.material3.Divider
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.AssistChip
import androidx.compose.material3.AssistChipDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.collectAsState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.fragment.app.FragmentActivity
import com.jarvis.client.data.activity.ActivityFeedEntry
import com.jarvis.client.data.activity.ActivityFeedStatus
import com.jarvis.client.data.local.PendingMessageEntity
import com.jarvis.client.data.model.ChatSession
import com.jarvis.client.data.model.DesktopSnapshot
import com.jarvis.client.data.model.IntrospectionResponse
import com.jarvis.client.data.model.LearningJournalResponse
import com.jarvis.client.data.model.SoulStateResponse
import com.jarvis.client.ui.components.GlassCard
import com.jarvis.client.ui.theme.AmberWarning
import com.jarvis.client.ui.theme.CyanAccent
import com.jarvis.client.ui.theme.DeepBlack
import com.jarvis.client.ui.theme.ErrorRed
import com.jarvis.client.ui.theme.GlassBorder
import com.jarvis.client.ui.theme.GlassWhite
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
    val context = LocalContext.current
    var desktopCommand by remember { mutableStateOf("") }
    var desktopKeyboardInput by remember { mutableStateOf("") }
    var showCostControlsDialog by remember { mutableStateOf(false) }
    var showReminderDialog by remember { mutableStateOf(false) }
    var reminderMessageInput by remember { mutableStateOf("") }
    var reminderWhenInput by remember { mutableStateOf("") }
    var dailyLimitInput by remember(uiState.costControls?.dailyLimit) {
        mutableStateOf(uiState.costControls?.dailyLimit?.toString().orEmpty())
    }
    var monthlyLimitInput by remember(uiState.costControls?.monthlyLimit) {
        mutableStateOf(uiState.costControls?.monthlyLimit?.toString().orEmpty())
    }

    val biometricAvailable = remember(context) {
        val activity = context as? FragmentActivity ?: return@remember false
        BiometricManager.from(activity).canAuthenticate(
            BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL
        ) == BiometricManager.BIOMETRIC_SUCCESS
    }

    fun unlockDesktop() {
        val activity = context as? FragmentActivity
        if (activity == null || !biometricAvailable) {
            viewModel.unlockDesktopTrust()
            return
        }
        val executor = activity.mainExecutor
        val prompt = BiometricPrompt(
            activity,
            executor,
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                    viewModel.unlockDesktopTrust()
                }
            }
        )
        val promptInfo = BiometricPrompt.PromptInfo.Builder()
            .setTitle("Unlock desktop control")
            .setSubtitle("Confirm your identity to access your PC")
            .setAllowedAuthenticators(
                BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL
            )
            .build()
        prompt.authenticate(promptInfo)
    }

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

            if (uiState.soulState != null || uiState.usageStats != null || uiState.costControls != null) {
                item {
                    SectionTitle("Monitoring")
                }

                item {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        SummaryCard(
                            modifier = Modifier.weight(1f),
                            title = "Mood",
                            value = uiState.soulState?.currentMood?.replaceFirstChar { it.uppercase() } ?: "--",
                            hint = "Bond ${(uiState.soulState?.relationshipDepth ?: 0f) * 100f}%"
                        )
                        SummaryCard(
                            modifier = Modifier.weight(1f),
                            title = "Session",
                            value = uiState.usageStats?.sessionTokens?.toString() ?: "--",
                            hint = "tokens now"
                        )
                        SummaryCard(
                            modifier = Modifier.weight(1f),
                            title = "Daily Cost",
                            value = uiState.costControls?.let { "$${String.format("%.2f", it.todayUsage)}" } ?: "--",
                            hint = uiState.costControls?.let { "limit $${String.format("%.2f", it.dailyLimit)}" } ?: "No limit"
                        )
                    }
                }

                val costControls = uiState.costControls
                if (costControls != null) {
                    item {
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            TextButton(onClick = { showCostControlsDialog = true }) {
                                Text("Edit limits", color = CyanAccent)
                            }
                            Text(
                                text = "Monthly $${String.format("%.2f", costControls.monthUsage)} / $${String.format("%.2f", costControls.monthlyLimit)}",
                                style = MaterialTheme.typography.bodySmall,
                                color = TextTertiary
                            )
                        }
                    }
                }
            }

            if (uiState.skills.isNotEmpty()) {
                item {
                    GlassCard {
                        Column(
                            modifier = Modifier.padding(16.dp),
                            verticalArrangement = Arrangement.spacedBy(12.dp)
                        ) {
                            Text(
                                text = "Skills",
                                style = MaterialTheme.typography.titleMedium,
                                color = TextPrimary
                            )
                            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                items(uiState.skills, key = { it.name }) { skill ->
                                    AssistChip(
                                        onClick = { viewModel.runSkill(skill.name) },
                                        label = { Text(skill.name) },
                                        leadingIcon = {
                                            Icon(Icons.Default.Bolt, contentDescription = null, modifier = Modifier.size(16.dp))
                                        },
                                        colors = AssistChipDefaults.assistChipColors(
                                            containerColor = GlassWhite,
                                            labelColor = TextPrimary
                                        )
                                    )
                                }
                            }
                        }
                    }
                }
            }

            if (uiState.soulState != null || uiState.learnings != null || uiState.introspection != null) {
                item {
                    SoulInsightsCard(
                        soulState = uiState.soulState,
                        learnings = uiState.learnings,
                        introspection = uiState.introspection
                    )
                }
            }

            item {
                SectionTitle("Mission Control")
            }

            item {
                DesktopMissionCard(
                    trustActive = uiState.desktopTrustStatus.active && uiState.desktopTrustStatus.trusted,
                    secondsRemaining = uiState.desktopTrustStatus.secondsRemaining,
                    statusMessage = uiState.desktopStatusMessage,
                    snapshot = uiState.desktopSnapshot,
                    controlConnected = uiState.desktopControlConnected,
                    desktopCommandResult = uiState.desktopCommandResult,
                    desktopActionResult = uiState.desktopActionResult,
                    desktopCommand = desktopCommand,
                    onDesktopCommandChange = { desktopCommand = it },
                    keyboardInput = desktopKeyboardInput,
                    onKeyboardInputChange = { desktopKeyboardInput = it },
                    onUnlock = ::unlockDesktop,
                    onLock = { viewModel.lockDesktopTrust() },
                    onRefreshSnapshot = { viewModel.refreshDesktopSnapshot() },
                    onSendCommand = {
                        viewModel.sendDesktopCommand(desktopCommand)
                        desktopCommand = ""
                    },
                    onSendText = {
                        viewModel.sendDesktopText(desktopKeyboardInput)
                        desktopKeyboardInput = ""
                    },
                    onSnapshotTap = { x, y -> viewModel.sendDesktopTap(x, y) },
                    onQuickAction = viewModel::runDesktopQuickAction,
                    onDoubleClick = viewModel::sendDesktopDoubleClick,
                    onRightClick = viewModel::sendDesktopRightClick,
                    onScrollUp = { viewModel.sendDesktopScroll(240) },
                    onScrollDown = { viewModel.sendDesktopScroll(-240) },
                    onSendEnter = { viewModel.sendDesktopHotkey(listOf("enter"), "Enter") },
                    onSwitchWindow = { viewModel.sendDesktopHotkey(listOf("alt", "tab"), "Alt+Tab") }
                )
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
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        SectionTitle("Upcoming Reminders")
                        TextButton(onClick = { showReminderDialog = true }) {
                            Text("Add", color = CyanAccent)
                        }
                    }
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
                            IconButton(onClick = { viewModel.deleteReminder(reminder) }) {
                                Icon(
                                    imageVector = Icons.Default.Delete,
                                    contentDescription = "Delete reminder",
                                    tint = TextTertiary
                                )
                            }
                        }
                    }
                }
            } else {
                item {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        SectionTitle("Upcoming Reminders")
                        TextButton(onClick = { showReminderDialog = true }) {
                            Text("Add", color = CyanAccent)
                        }
                    }
                }
                item {
                    EmptyPanel("No reminders yet.")
                }
            }

            if (uiState.goals.isNotEmpty()) {
                item {
                    SectionTitle("Goals")
                }
                items(uiState.goals, key = { it.id }) { goal ->
                    GoalCard(
                        goal = goal,
                        onCompleteMilestone = viewModel::completeGoalMilestone
                    )
                }
            }
        }
    }

    if (showCostControlsDialog) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { showCostControlsDialog = false },
            containerColor = SurfaceDark,
            title = { Text("Cost controls", color = TextPrimary) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedTextField(
                        value = dailyLimitInput,
                        onValueChange = { dailyLimitInput = it.filter { ch -> ch.isDigit() || ch == '.' } },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("Daily limit") },
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = PrimaryPurple,
                            unfocusedBorderColor = GlassBorder
                        )
                    )
                    OutlinedTextField(
                        value = monthlyLimitInput,
                        onValueChange = { monthlyLimitInput = it.filter { ch -> ch.isDigit() || ch == '.' } },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("Monthly limit") },
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = CyanAccent,
                            unfocusedBorderColor = GlassBorder
                        )
                    )
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        viewModel.updateCostControls(
                            dailyLimit = dailyLimitInput.toDoubleOrNull() ?: 0.0,
                            monthlyLimit = monthlyLimitInput.toDoubleOrNull() ?: 0.0
                        )
                        showCostControlsDialog = false
                    }
                ) {
                    Text("Save", color = PrimaryPurple)
                }
            },
            dismissButton = {
                TextButton(onClick = { showCostControlsDialog = false }) {
                    Text("Cancel", color = TextSecondary)
                }
            }
        )
    }

    if (showReminderDialog) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { showReminderDialog = false },
            containerColor = SurfaceDark,
            title = { Text("New reminder", color = TextPrimary) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedTextField(
                        value = reminderMessageInput,
                        onValueChange = { reminderMessageInput = it },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("Message") },
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = PrimaryPurple,
                            unfocusedBorderColor = GlassBorder
                        )
                    )
                    OutlinedTextField(
                        value = reminderWhenInput,
                        onValueChange = { reminderWhenInput = it },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("When") },
                        placeholder = { Text("in 10 minutes") },
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = CyanAccent,
                            unfocusedBorderColor = GlassBorder
                        )
                    )
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        viewModel.createReminder(reminderMessageInput, reminderWhenInput)
                        showReminderDialog = false
                        reminderMessageInput = ""
                        reminderWhenInput = ""
                    },
                    enabled = reminderMessageInput.isNotBlank() && reminderWhenInput.isNotBlank()
                ) {
                    Text("Save", color = PrimaryPurple)
                }
            },
            dismissButton = {
                TextButton(onClick = { showReminderDialog = false }) {
                    Text("Cancel", color = TextSecondary)
                }
            }
        )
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
private fun SoulInsightsCard(
    soulState: SoulStateResponse?,
    learnings: LearningJournalResponse?,
    introspection: IntrospectionResponse?
) {
    GlassCard {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Surface(
                    color = PrimaryPurple.copy(alpha = 0.14f),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Icon(
                        imageVector = Icons.Default.Psychology,
                        contentDescription = null,
                        tint = PrimaryPurple,
                        modifier = Modifier.padding(10.dp)
                    )
                }
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(
                        text = "Soul Insights",
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary
                    )
                    Text(
                        text = "${soulState?.relationshipLevel?.replace('_', ' ') ?: "brand new"} · ${soulState?.totalInteractions ?: 0} interactions",
                        style = MaterialTheme.typography.bodySmall,
                        color = TextSecondary
                    )
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                SummaryCard(
                    modifier = Modifier.weight(1f),
                    title = "Intensity",
                    value = "${((soulState?.moodIntensity ?: 0f) * 100).toInt()}%",
                    hint = "Current mood"
                )
                SummaryCard(
                    modifier = Modifier.weight(1f),
                    title = "Bond",
                    value = "${((soulState?.relationshipDepth ?: 0f) * 100).toInt()}%",
                    hint = "Relationship depth"
                )
            }

            if (!learnings?.recentLearnings.isNullOrEmpty()) {
                Text(
                    text = "Recent Learnings",
                    style = MaterialTheme.typography.labelMedium,
                    color = TextTertiary
                )
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    learnings?.recentLearnings?.take(3)?.forEach { learning ->
                        Surface(
                            color = GlassWhite,
                            shape = RoundedCornerShape(14.dp)
                        ) {
                            Text(
                                text = learning["fact"]
                                    ?: learning["text"]
                                    ?: learning["content"]
                                    ?: learning.values.firstOrNull().orEmpty(),
                                modifier = Modifier.padding(12.dp),
                                style = MaterialTheme.typography.bodySmall,
                                color = TextSecondary
                            )
                        }
                    }
                }
            }

            if (!introspection?.recentReflections.isNullOrEmpty()) {
                Text(
                    text = "Recent Reflections",
                    style = MaterialTheme.typography.labelMedium,
                    color = TextTertiary
                )
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    introspection?.recentReflections?.take(2)?.forEach { reflection ->
                        Surface(
                            color = GlassWhite,
                            shape = RoundedCornerShape(14.dp)
                        ) {
                            Text(
                                text = reflection,
                                modifier = Modifier.padding(12.dp),
                                style = MaterialTheme.typography.bodySmall,
                                color = TextSecondary
                            )
                        }
                    }
                }
            }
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
private fun GoalCard(
    goal: com.jarvis.client.data.model.Goal,
    onCompleteMilestone: (String, String) -> Unit
) {
    GlassCard {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(
                        text = goal.title,
                        style = MaterialTheme.typography.bodyLarge,
                        color = TextPrimary
                    )
                    if (!goal.description.isNullOrBlank()) {
                        Text(
                            text = goal.description,
                            style = MaterialTheme.typography.bodySmall,
                            color = TextSecondary
                        )
                    }
                }
                Text(
                    text = "${(goal.progressFraction * 100).toInt()}%",
                    style = MaterialTheme.typography.labelMedium,
                    color = CyanAccent
                )
            }

            if (goal.milestones.isNotEmpty()) {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    goal.milestones.take(4).forEach { milestone ->
                        Surface(
                            color = GlassWhite,
                            shape = RoundedCornerShape(14.dp)
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(12.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(
                                    text = milestone.title,
                                    modifier = Modifier.weight(1f),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = if (milestone.done) TextTertiary else TextPrimary
                                )
                                TextButton(
                                    onClick = { onCompleteMilestone(goal.id, milestone.id) },
                                    enabled = !milestone.done
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.CheckCircle,
                                        contentDescription = null,
                                        tint = if (milestone.done) TealSuccess else CyanAccent,
                                        modifier = Modifier.size(16.dp)
                                    )
                                    Spacer(modifier = Modifier.width(6.dp))
                                    Text(
                                        text = if (milestone.done) "Done" else "Complete",
                                        color = if (milestone.done) TealSuccess else CyanAccent
                                    )
                                }
                            }
                        }
                    }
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
                    text = "Retries: ${message.retryCount} - ${if (message.isRealtime) "Agent mode" else "Chat mode"}",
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
                    text = "${session.messageCount} messages - ${session.deviceName}",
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
private fun DesktopMissionCard(
    trustActive: Boolean,
    secondsRemaining: Int,
    statusMessage: String,
    snapshot: DesktopSnapshot?,
    controlConnected: Boolean,
    desktopCommandResult: String?,
    desktopActionResult: String?,
    desktopCommand: String,
    onDesktopCommandChange: (String) -> Unit,
    keyboardInput: String,
    onKeyboardInputChange: (String) -> Unit,
    onUnlock: () -> Unit,
    onLock: () -> Unit,
    onRefreshSnapshot: () -> Unit,
    onSendCommand: () -> Unit,
    onSendText: () -> Unit,
    onSnapshotTap: (Float, Float) -> Unit,
    onQuickAction: (String) -> Unit,
    onDoubleClick: () -> Unit,
    onRightClick: () -> Unit,
    onScrollUp: () -> Unit,
    onScrollDown: () -> Unit,
    onSendEnter: () -> Unit,
    onSwitchWindow: () -> Unit
) {
    GlassCard {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(
                        text = "Iron Man Companion",
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary
                    )
                    Text(
                        text = statusMessage,
                        style = MaterialTheme.typography.bodySmall,
                        color = if (trustActive) CyanAccent else TextSecondary
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (trustActive) {
                        AssistChip(
                            onClick = onLock,
                            label = { Text("Lock") },
                            leadingIcon = {
                                Icon(Icons.Default.Lock, contentDescription = null)
                            },
                            colors = AssistChipDefaults.assistChipColors(
                                containerColor = ErrorRed.copy(alpha = 0.18f),
                                labelColor = ErrorRed
                            )
                        )
                    } else {
                        AssistChip(
                            onClick = onUnlock,
                            label = { Text("Unlock") },
                            leadingIcon = {
                                Icon(Icons.Default.Security, contentDescription = null)
                            },
                            colors = AssistChipDefaults.assistChipColors(
                                containerColor = PrimaryPurple.copy(alpha = 0.18f),
                                labelColor = PrimaryPurple
                            )
                        )
                    }
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                SummaryCard(
                    modifier = Modifier.weight(1f),
                    title = "Desktop",
                    value = if (trustActive) "Live" else "Locked",
                    hint = if (controlConnected) "Control relay online" else "Secure companion standby"
                )
                SummaryCard(
                    modifier = Modifier.weight(1f),
                    title = "Trust TTL",
                    value = if (trustActive) "${secondsRemaining}s" else "--",
                    hint = "Idle timeout"
                )
            }

            if (snapshot != null) {
                DesktopSnapshotPanel(snapshot = snapshot, onTap = onSnapshotTap)
            } else {
                Surface(
                    color = GlassWhite,
                    shape = RoundedCornerShape(18.dp)
                ) {
                    Text(
                        text = "Unlock the desktop session to watch your PC and drive it from the phone.",
                        modifier = Modifier.padding(16.dp),
                        style = MaterialTheme.typography.bodyMedium,
                        color = TextSecondary
                    )
                }
            }

            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(
                    listOf(
                        "Double click" to onDoubleClick,
                        "Right click" to onRightClick,
                        "Scroll up" to onScrollUp,
                        "Scroll down" to onScrollDown,
                        "Enter" to onSendEnter,
                        "Alt+Tab" to onSwitchWindow
                    )
                ) { (label, action) ->
                    AssistChip(
                        onClick = action,
                        enabled = trustActive && controlConnected,
                        label = { Text(label) },
                        colors = AssistChipDefaults.assistChipColors(
                            containerColor = GlassWhite,
                            labelColor = TextPrimary,
                            disabledContainerColor = GlassWhite.copy(alpha = 0.5f),
                            disabledLabelColor = TextTertiary
                        )
                    )
                }
            }

            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(
                    listOf(
                        "Focus mode" to "Turn on focus mode on my PC and mute distractions.",
                        "Study session" to "Start a study session on my PC.",
                        "Show desktop" to "Show me what is on my desktop right now.",
                        "Mute desktop" to "Mute audio on my PC.",
                        "Open browser" to "Open my default browser on the desktop.",
                        "Summarize screen" to "Summarize the error or task visible on my desktop."
                    )
                ) { (label, command) ->
                    AssistChip(
                        onClick = { onQuickAction(command) },
                        label = { Text(label) },
                        leadingIcon = {
                            Icon(Icons.Default.Bolt, contentDescription = null, modifier = Modifier.size(16.dp))
                        },
                        colors = AssistChipDefaults.assistChipColors(
                            containerColor = GlassWhite,
                            labelColor = TextPrimary
                        )
                    )
                }
            }

            OutlinedTextField(
                value = desktopCommand,
                onValueChange = onDesktopCommandChange,
                modifier = Modifier.fillMaxWidth(),
                label = { Text("Desktop command") },
                placeholder = { Text("Open VS Code and focus the terminal") },
                trailingIcon = {
                    IconButton(onClick = onSendCommand, enabled = trustActive && desktopCommand.isNotBlank()) {
                        Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "Send desktop command")
                    }
                },
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = PrimaryPurple,
                    unfocusedBorderColor = GlassBorder
                )
            )

            OutlinedTextField(
                value = keyboardInput,
                onValueChange = onKeyboardInputChange,
                modifier = Modifier.fillMaxWidth(),
                label = { Text("Remote keyboard") },
                placeholder = { Text("Type into the focused desktop app") },
                trailingIcon = {
                    IconButton(onClick = onSendText, enabled = trustActive && keyboardInput.isNotBlank()) {
                        Icon(Icons.Default.Keyboard, contentDescription = "Send text")
                    }
                },
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = CyanAccent,
                    unfocusedBorderColor = GlassBorder
                )
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Button(
                    onClick = onRefreshSnapshot,
                    modifier = Modifier.weight(1f),
                    colors = ButtonDefaults.buttonColors(containerColor = SurfaceDark)
                ) {
                    Icon(Icons.Default.Refresh, contentDescription = null)
                    Spacer(modifier = Modifier.width(8.dp))
                    Text("Refresh")
                }
                Button(
                    onClick = onSendCommand,
                    modifier = Modifier.weight(1f),
                    enabled = trustActive && desktopCommand.isNotBlank(),
                    colors = ButtonDefaults.buttonColors(containerColor = PrimaryPurple)
                ) {
                    Icon(Icons.Default.Computer, contentDescription = null)
                    Spacer(modifier = Modifier.width(8.dp))
                    Text("Run")
                }
            }

            if (!desktopCommandResult.isNullOrBlank()) {
                Surface(
                    color = PrimaryPurple.copy(alpha = 0.14f),
                    shape = RoundedCornerShape(16.dp)
                ) {
                    Text(
                        text = desktopCommandResult,
                        modifier = Modifier.padding(14.dp),
                        style = MaterialTheme.typography.bodyMedium,
                        color = TextPrimary
                    )
                }
            }

            if (!desktopActionResult.isNullOrBlank()) {
                Surface(
                    color = CyanAccent.copy(alpha = 0.12f),
                    shape = RoundedCornerShape(16.dp)
                ) {
                    Text(
                        text = desktopActionResult,
                        modifier = Modifier.padding(14.dp),
                        style = MaterialTheme.typography.bodySmall,
                        color = TextPrimary
                    )
                }
            }
        }
    }
}

@Composable
private fun DesktopSnapshotPanel(
    snapshot: DesktopSnapshot,
    onTap: (Float, Float) -> Unit
) {
    val bitmap = remember(snapshot.imageBase64) {
        runCatching {
            val bytes = Base64.decode(snapshot.imageBase64, Base64.DEFAULT)
            BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
        }.getOrNull()
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(
            text = snapshot.activeWindow.title.ifBlank { "Desktop overview" },
            style = MaterialTheme.typography.bodyLarge,
            color = TextPrimary
        )
        Text(
            text = "${snapshot.activeWindow.process} - tap preview to click on desktop",
            style = MaterialTheme.typography.bodySmall,
            color = TextTertiary
        )
        if (bitmap != null) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(220.dp)
                    .clip(RoundedCornerShape(18.dp))
                    .background(Color.Black)
                    .pointerInput(snapshot.imageBase64) {
                        detectTapGestures { offset ->
                            val width = size.width.takeIf { it > 0 } ?: return@detectTapGestures
                            val height = size.height.takeIf { it > 0 } ?: return@detectTapGestures
                            onTap(offset.x / width, offset.y / height)
                        }
                    }
            ) {
                Image(
                    bitmap = bitmap,
                    contentDescription = "Desktop snapshot",
                    modifier = Modifier.fillMaxSize()
                )
            }
        }
        Surface(
            color = GlassWhite,
            shape = RoundedCornerShape(16.dp)
        ) {
            Text(
                text = snapshot.summary,
                modifier = Modifier.padding(14.dp),
                style = MaterialTheme.typography.bodySmall,
                color = TextSecondary
            )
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
