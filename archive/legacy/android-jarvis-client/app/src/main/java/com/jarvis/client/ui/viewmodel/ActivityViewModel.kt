package com.jarvis.client.ui.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.data.activity.ActivityFeedEntry
import com.jarvis.client.data.activity.ActivityFeedStatus
import com.jarvis.client.data.activity.ActivityFeedStore
import com.jarvis.client.data.api.DesktopControlEvent
import com.jarvis.client.data.api.DesktopControlManager
import com.jarvis.client.data.api.WebSocketManager
import com.jarvis.client.data.local.PendingMessageEntity
import com.jarvis.client.data.model.ChatSession
import com.jarvis.client.data.model.CostControlsStatus
import com.jarvis.client.data.model.DesktopSnapshot
import com.jarvis.client.data.model.DesktopTrustStatus
import com.jarvis.client.data.model.DesktopWatchSessionResponse
import com.jarvis.client.data.model.Goal
import com.jarvis.client.data.model.HealthResponse
import com.jarvis.client.data.model.IntrospectionResponse
import com.jarvis.client.data.model.LearningJournalResponse
import com.jarvis.client.data.model.Reminder
import com.jarvis.client.data.model.SkillItem
import com.jarvis.client.data.model.SoulStateResponse
import com.jarvis.client.data.model.UsageStats
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import com.jarvis.client.service.MissionNotificationManager
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.async
import kotlinx.coroutines.launch
import kotlinx.coroutines.supervisorScope
import javax.inject.Inject

data class ActivityUiState(
    val isLoading: Boolean = false,
    val healthStatus: HealthResponse? = null,
    val soulState: SoulStateResponse? = null,
    val learnings: LearningJournalResponse? = null,
    val introspection: IntrospectionResponse? = null,
    val usageStats: UsageStats? = null,
    val costControls: CostControlsStatus? = null,
    val skills: List<SkillItem> = emptyList(),
    val goals: List<Goal> = emptyList(),
    val reminders: List<Reminder> = emptyList(),
    val recentSessions: List<ChatSession> = emptyList(),
    val recentActivity: List<ActivityFeedEntry> = emptyList(),
    val pendingMessages: List<PendingMessageEntity> = emptyList(),
    val isWebSocketConnected: Boolean = false,
    val desktopTrustStatus: DesktopTrustStatus = DesktopTrustStatus(),
    val desktopWatchSession: DesktopWatchSessionResponse? = null,
    val desktopSnapshot: DesktopSnapshot? = null,
    val desktopControlConnected: Boolean = false,
    val desktopStatusMessage: String = "Desktop standby",
    val desktopCommandResult: String? = null,
    val desktopActionResult: String? = null,
    val error: String? = null
)

@HiltViewModel
class ActivityViewModel @Inject constructor(
    private val repository: JarvisRepository,
    private val webSocketManager: WebSocketManager,
    private val activityFeedStore: ActivityFeedStore,
    private val desktopControlManager: DesktopControlManager,
    private val missionNotificationManager: MissionNotificationManager
) : ViewModel() {

    private val _uiState = MutableStateFlow(ActivityUiState())
    val uiState: StateFlow<ActivityUiState> = _uiState.asStateFlow()

    init {
        observeWebSocketStatus()
        observeActivityFeed()
        observePendingQueue()
        observeDesktopControl()
    }

    private fun observeWebSocketStatus() {
        viewModelScope.launch {
            webSocketManager.connectionState.collectLatest { connected ->
                _uiState.update { it.copy(isWebSocketConnected = connected) }
            }
        }
    }

    private fun observeActivityFeed() {
        viewModelScope.launch {
            activityFeedStore.entries.collectLatest { entries ->
                _uiState.update { it.copy(recentActivity = entries.take(12)) }
            }
        }
    }

    private fun observePendingQueue() {
        viewModelScope.launch {
            repository.getPendingMessages().collectLatest { pending ->
                _uiState.update { it.copy(pendingMessages = pending.take(5)) }
            }
        }
    }

    fun refresh() {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, error = null) }
            supervisorScope {
                val calls = listOf(
                    async { fetchHealth() },
                    async { fetchSoulState() },
                    async { fetchLearnings() },
                    async { fetchIntrospection() },
                    async { fetchUsageStats() },
                    async { fetchCostControls() },
                    async { fetchSkills() },
                    async { fetchGoals() },
                    async { fetchReminders() },
                    async { fetchSessions() },
                    async { fetchDesktopTrustStatus() }
                )
                calls.forEach { it.await() }
            }
            _uiState.update { it.copy(isLoading = false) }
        }
    }

    fun unlockDesktopTrust() {
        viewModelScope.launch {
            when (val result = repository.unlockDesktopTrust()) {
                is ApiResult.Success -> {
                    activityFeedStore.record(
                        source = "desktop",
                        title = "Trusted desktop session unlocked",
                        detail = "Remote companion access granted for ${result.data.secondsRemaining}s",
                        status = ActivityFeedStatus.SUCCESS
                    )
                    _uiState.update {
                        it.copy(
                            desktopTrustStatus = DesktopTrustStatus(
                                active = true,
                                trusted = true,
                                sessionId = result.data.sessionId,
                                trustedUntil = result.data.trustedUntil,
                                secondsRemaining = result.data.secondsRemaining,
                                deviceName = result.data.deviceName
                            ),
                            desktopStatusMessage = "Trusted session active",
                            desktopActionResult = null
                        )
                    }
                    ensureDesktopWatchSession(forceRefresh = true)
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message, desktopStatusMessage = "Desktop unlock failed") }
                    activityFeedStore.record(
                        source = "desktop",
                        title = "Desktop unlock failed",
                        detail = result.message,
                        status = ActivityFeedStatus.ERROR
                    )
                }
            }
        }
    }

    fun lockDesktopTrust() {
        viewModelScope.launch {
            repository.lockDesktopTrust()
            desktopControlManager.lockSession()
            desktopControlManager.disconnect()
            _uiState.update {
                it.copy(
                    desktopTrustStatus = DesktopTrustStatus(),
                    desktopWatchSession = null,
                    desktopSnapshot = null,
                    desktopControlConnected = false,
                    desktopStatusMessage = "Desktop locked",
                    desktopCommandResult = null,
                    desktopActionResult = null
                )
            }
            activityFeedStore.record(
                source = "desktop",
                title = "Desktop session locked",
                detail = "Trusted remote access was revoked",
                status = ActivityFeedStatus.INFO
            )
        }
    }

    fun refreshDesktopSnapshot() {
        viewModelScope.launch {
            when (val result = repository.getDesktopSnapshot(detailLevel = "brief", includeImage = true)) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            desktopSnapshot = result.data,
                            desktopStatusMessage = result.data.activeWindow.title.ifBlank { "Desktop snapshot refreshed" }
                        )
                    }
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message, desktopStatusMessage = "Snapshot failed") }
                }
            }
        }
    }

    fun runDesktopQuickAction(command: String) {
        sendDesktopCommand(command)
    }

    fun runSkill(skillName: String) {
        viewModelScope.launch {
            when (val result = repository.runSkill(skillName)) {
                is ApiResult.Success -> {
                    activityFeedStore.record(
                        source = "skills",
                        title = "Skill triggered",
                        detail = skillName,
                        status = ActivityFeedStatus.SUCCESS
                    )
                    missionNotificationManager.notifyMission(
                        title = "Skill started",
                        message = skillName
                    )
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message) }
                    activityFeedStore.record(
                        source = "skills",
                        title = "Skill failed",
                        detail = result.message,
                        status = ActivityFeedStatus.ERROR
                    )
                }
            }
        }
    }

    fun createReminder(message: String, whenText: String) {
        if (message.isBlank() || whenText.isBlank()) {
            _uiState.update { it.copy(error = "Reminder message and time are required") }
            return
        }
        viewModelScope.launch {
            when (val result = repository.createReminder(message, whenText)) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            reminders = (listOf(result.data) + it.reminders)
                                .sortedBy { reminder -> reminder.scheduledAt }
                                .take(6),
                            error = null
                        )
                    }
                    activityFeedStore.record(
                        source = "reminders",
                        title = "Reminder created",
                        detail = result.data.message,
                        status = ActivityFeedStatus.SUCCESS
                    )
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message) }
                }
            }
        }
    }

    fun deleteReminder(reminder: Reminder) {
        viewModelScope.launch {
            when (val result = repository.deleteReminder(reminder.id)) {
                is ApiResult.Success -> {
                    _uiState.update { it.copy(reminders = it.reminders.filterNot { item -> item.id == reminder.id }, error = null) }
                    activityFeedStore.record(
                        source = "reminders",
                        title = "Reminder deleted",
                        detail = reminder.message,
                        status = ActivityFeedStatus.INFO
                    )
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message) }
                }
            }
        }
    }

    fun completeGoalMilestone(goalId: String, milestoneId: String) {
        viewModelScope.launch {
            when (val result = repository.completeMilestone(goalId, milestoneId)) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            goals = it.goals.map { goal -> if (goal.id == result.data.id) result.data else goal },
                            error = null
                        )
                    }
                    activityFeedStore.record(
                        source = "goals",
                        title = "Goal progress updated",
                        detail = result.data.title,
                        status = ActivityFeedStatus.SUCCESS
                    )
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message) }
                }
            }
        }
    }

    fun updateCostControls(dailyLimit: Double, monthlyLimit: Double) {
        if (dailyLimit <= 0.0 || monthlyLimit <= 0.0) {
            _uiState.update { it.copy(error = "Cost limits must be greater than zero") }
            return
        }
        viewModelScope.launch {
            when (val result = repository.updateCostControls(dailyLimit = dailyLimit, monthlyLimit = monthlyLimit)) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            costControls = result.data,
                            error = null
                        )
                    }
                    activityFeedStore.record(
                        source = "monitoring",
                        title = "Cost controls updated",
                        detail = "Daily $${"%.2f".format(dailyLimit)} · Monthly $${"%.2f".format(monthlyLimit)}",
                        status = ActivityFeedStatus.SUCCESS
                    )
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message) }
                }
            }
        }
    }

    fun sendDesktopCommand(command: String) {
        if (command.isBlank()) return
        viewModelScope.launch {
            _uiState.update { it.copy(desktopStatusMessage = "Running desktop command...") }
            when (val result = repository.executeDesktopAgent(command, _uiState.value.desktopTrustStatus.sessionId, includeSnapshot = true)) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            desktopCommandResult = result.data.response,
                            desktopSnapshot = result.data.afterSnapshot ?: result.data.beforeSnapshot ?: it.desktopSnapshot,
                            desktopStatusMessage = "Desktop command complete"
                        )
                    }
                    activityFeedStore.record(
                        source = "desktop",
                        title = "Desktop command complete",
                        detail = result.data.response.take(140),
                        status = ActivityFeedStatus.SUCCESS
                    )
                    missionNotificationManager.notifyMission(
                        title = "Desktop task complete",
                        message = result.data.response.take(180)
                    )
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message, desktopStatusMessage = "Desktop command failed") }
                    activityFeedStore.record(
                        source = "desktop",
                        title = "Desktop command failed",
                        detail = result.message,
                        status = ActivityFeedStatus.ERROR
                    )
                    missionNotificationManager.notifyAlert(
                        title = "Desktop task failed",
                        message = result.message
                    )
                }
            }
        }
    }

    fun sendDesktopTap(normalizedX: Float, normalizedY: Float) {
        sendDesktopControlAction(
            action = "click",
            x = normalizedX,
            y = normalizedY,
            pendingMessage = "Sending click..."
        )
    }

    fun sendDesktopText(text: String) {
        if (text.isBlank()) return
        sendDesktopControlAction(
            action = "type_text",
            text = text,
            pendingMessage = "Sending text..."
        )
    }

    fun sendDesktopDoubleClick() {
        sendDesktopControlAction(
            action = "double_click",
            pendingMessage = "Sending double click..."
        )
    }

    fun sendDesktopRightClick() {
        sendDesktopControlAction(
            action = "right_click",
            pendingMessage = "Sending right click..."
        )
    }

    fun sendDesktopScroll(delta: Int) {
        sendDesktopControlAction(
            action = "scroll",
            delta = delta,
            pendingMessage = if (delta >= 0) "Scrolling up..." else "Scrolling down..."
        )
    }

    fun sendDesktopHotkey(keys: List<String>, label: String) {
        if (keys.isEmpty()) return
        sendDesktopControlAction(
            action = "hotkey",
            keys = keys,
            pendingMessage = "Sending $label..."
        )
    }

    private suspend fun fetchHealth() {
        when (val result = repository.getHealth()) {
            is ApiResult.Success -> _uiState.update { it.copy(healthStatus = result.data) }
            is ApiResult.Error -> _uiState.update { it.copy(error = result.message) }
        }
    }

    private suspend fun fetchSoulState() {
        when (val result = repository.getSoulState()) {
            is ApiResult.Success -> _uiState.update { it.copy(soulState = result.data) }
            is ApiResult.Error -> Unit
        }
    }

    private suspend fun fetchUsageStats() {
        when (val result = repository.getUsageStats()) {
            is ApiResult.Success -> _uiState.update { it.copy(usageStats = result.data) }
            is ApiResult.Error -> Unit
        }
    }

    private suspend fun fetchLearnings() {
        when (val result = repository.getLearnings()) {
            is ApiResult.Success -> _uiState.update { it.copy(learnings = result.data) }
            is ApiResult.Error -> Unit
        }
    }

    private suspend fun fetchIntrospection() {
        when (val result = repository.getIntrospection()) {
            is ApiResult.Success -> _uiState.update { it.copy(introspection = result.data) }
            is ApiResult.Error -> Unit
        }
    }

    private suspend fun fetchCostControls() {
        when (val result = repository.getCostControls()) {
            is ApiResult.Success -> _uiState.update { it.copy(costControls = result.data) }
            is ApiResult.Error -> Unit
        }
    }

    private suspend fun fetchSkills() {
        when (val result = repository.getSkills()) {
            is ApiResult.Success -> _uiState.update { it.copy(skills = result.data.take(6)) }
            is ApiResult.Error -> Unit
        }
    }

    private suspend fun fetchGoals() {
        when (val result = repository.getGoals("active")) {
            is ApiResult.Success -> _uiState.update { it.copy(goals = result.data.take(4)) }
            is ApiResult.Error -> Unit
        }
    }

    private suspend fun fetchReminders() {
        when (val result = repository.getReminders()) {
            is ApiResult.Success -> _uiState.update { it.copy(reminders = result.data.take(4)) }
            is ApiResult.Error -> Unit
        }
    }

    private suspend fun fetchSessions() {
        when (val result = repository.getChatSessions()) {
            is ApiResult.Success -> _uiState.update { it.copy(recentSessions = result.data.take(6)) }
            is ApiResult.Error -> Unit
        }
    }

    private suspend fun fetchDesktopTrustStatus() {
        when (val result = repository.getDesktopTrustStatus()) {
            is ApiResult.Success -> {
                _uiState.update { it.copy(desktopTrustStatus = result.data) }
                if (result.data.active && result.data.trusted) {
                    ensureDesktopWatchSession()
                }
            }
            is ApiResult.Error -> Unit
        }
    }

    private fun ensureDesktopWatchSession(forceRefresh: Boolean = false) {
        viewModelScope.launch {
            if (!forceRefresh && _uiState.value.desktopWatchSession != null) {
                if (!_uiState.value.desktopControlConnected) {
                    connectDesktopControl(_uiState.value.desktopWatchSession!!)
                } else {
                    desktopControlManager.requestSnapshot(includeImage = true)
                }
                return@launch
            }
            when (val result = repository.createDesktopWatchSession(mode = "webrtc")) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            desktopWatchSession = result.data,
                            desktopStatusMessage = if (result.data.mode.contains("snapshot", ignoreCase = true)) {
                                "Desktop session ready (snapshot mode)"
                            } else {
                                "Desktop session ready"
                            }
                        )
                    }
                    connectDesktopControl(result.data)
                    refreshDesktopSnapshot()
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message, desktopStatusMessage = "Desktop session failed") }
                }
            }
        }
    }

    private fun connectDesktopControl(session: DesktopWatchSessionResponse) {
        desktopControlManager.connect(
            sessionId = session.sessionId,
            baseUrl = session.controlUrl,
            remoteToken = session.remoteControlToken
        )
    }

    private fun observeDesktopControl() {
        viewModelScope.launch {
            desktopControlManager.events.collectLatest { event ->
                when (event) {
                    is DesktopControlEvent.Connecting -> {
                        _uiState.update {
                            it.copy(
                                desktopControlConnected = false,
                                desktopStatusMessage = "Connecting desktop relay (${event.attempt})"
                            )
                        }
                    }
                    DesktopControlEvent.Connected -> {
                        _uiState.update { it.copy(desktopControlConnected = true, desktopStatusMessage = "Desktop relay connected") }
                        desktopControlManager.requestSnapshot(includeImage = true)
                    }
                    DesktopControlEvent.Disconnected -> {
                        _uiState.update { it.copy(desktopControlConnected = false, desktopStatusMessage = "Desktop relay offline") }
                    }
                    is DesktopControlEvent.Ready -> {
                        _uiState.update { it.copy(desktopStatusMessage = "Desktop control ready") }
                    }
                    is DesktopControlEvent.Snapshot -> {
                        _uiState.update { it.copy(desktopSnapshot = event.snapshot, desktopStatusMessage = "Live desktop updated") }
                    }
                    is DesktopControlEvent.ControlResult -> {
                        val status = if (event.error.isBlank()) ActivityFeedStatus.INFO else ActivityFeedStatus.WARNING
                        val detail = if (event.error.isBlank()) {
                            "${event.action.replace('_', ' ')}: ${event.status.ifBlank { "ok" }}"
                        } else {
                            "${event.action.replace('_', ' ')} failed: ${event.error}"
                        }
                        _uiState.update {
                            it.copy(
                                desktopActionResult = detail,
                                desktopStatusMessage = if (event.error.isBlank()) {
                                    "Desktop action applied"
                                } else {
                                    "Desktop action failed"
                                }
                            )
                        }
                        if (event.error.isBlank()) {
                            desktopControlManager.requestSnapshot(includeImage = true)
                        }
                        activityFeedStore.record(
                            source = "desktop",
                            title = "Control action: ${event.action}",
                            detail = if (event.error.isBlank()) event.status else event.error,
                            status = status
                        )
                    }
                    is DesktopControlEvent.Info -> {
                        _uiState.update { it.copy(desktopStatusMessage = event.message) }
                    }
                    is DesktopControlEvent.Error -> {
                        _uiState.update {
                            it.copy(
                                error = event.message,
                                desktopStatusMessage = "Desktop control error",
                                desktopActionResult = event.message
                            )
                        }
                        activityFeedStore.record(
                            source = "desktop",
                            title = "Desktop control error",
                            detail = event.message,
                            status = ActivityFeedStatus.ERROR
                        )
                        missionNotificationManager.notifyAlert(
                            title = "Desktop control error",
                            message = event.message
                        )
                    }
                }
            }
        }
    }

    private fun sendDesktopControlAction(
        action: String,
        x: Float? = null,
        y: Float? = null,
        delta: Int? = null,
        text: String? = null,
        key: String? = null,
        keys: List<String> = emptyList(),
        pendingMessage: String
    ) {
        val state = _uiState.value
        if (!(state.desktopTrustStatus.active && state.desktopTrustStatus.trusted)) {
            _uiState.update {
                it.copy(
                    error = "Unlock desktop control before sending actions",
                    desktopStatusMessage = "Desktop locked"
                )
            }
            return
        }
        if (!state.desktopControlConnected) {
            _uiState.update {
                it.copy(
                    error = "Desktop relay is offline",
                    desktopStatusMessage = "Desktop relay offline"
                )
            }
            return
        }
        _uiState.update { it.copy(desktopStatusMessage = pendingMessage, desktopActionResult = null, error = null) }
        desktopControlManager.sendAction(
            com.jarvis.client.data.model.DesktopControlAction(
                action = action,
                x = x?.coerceIn(0f, 1f),
                y = y?.coerceIn(0f, 1f),
                delta = delta,
                text = text,
                key = key,
                keys = keys
            )
        )
    }
}
