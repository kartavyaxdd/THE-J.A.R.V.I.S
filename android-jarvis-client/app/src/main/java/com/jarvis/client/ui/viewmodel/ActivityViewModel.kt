package com.jarvis.client.ui.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.data.activity.ActivityFeedEntry
import com.jarvis.client.data.activity.ActivityFeedStore
import com.jarvis.client.data.api.WebSocketManager
import com.jarvis.client.data.local.PendingMessageEntity
import com.jarvis.client.data.model.ChatSession
import com.jarvis.client.data.model.Goal
import com.jarvis.client.data.model.HealthResponse
import com.jarvis.client.data.model.Reminder
import com.jarvis.client.data.model.SoulStateResponse
import com.jarvis.client.data.model.UsageStats
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class ActivityUiState(
    val isLoading: Boolean = false,
    val healthStatus: HealthResponse? = null,
    val soulState: SoulStateResponse? = null,
    val usageStats: UsageStats? = null,
    val goals: List<Goal> = emptyList(),
    val reminders: List<Reminder> = emptyList(),
    val recentSessions: List<ChatSession> = emptyList(),
    val recentActivity: List<ActivityFeedEntry> = emptyList(),
    val pendingMessages: List<PendingMessageEntity> = emptyList(),
    val isWebSocketConnected: Boolean = false,
    val error: String? = null
)

@HiltViewModel
class ActivityViewModel @Inject constructor(
    private val repository: JarvisRepository,
    private val webSocketManager: WebSocketManager,
    private val activityFeedStore: ActivityFeedStore
) : ViewModel() {

    private val _uiState = MutableStateFlow(ActivityUiState())
    val uiState: StateFlow<ActivityUiState> = _uiState.asStateFlow()

    init {
        observeWebSocketStatus()
        observeActivityFeed()
        observePendingQueue()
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
            launch { fetchHealth() }
            launch { fetchSoulState() }
            launch { fetchUsageStats() }
            launch { fetchGoals() }
            launch { fetchReminders() }
            launch { fetchSessions() }
        }
    }

    private suspend fun fetchHealth() {
        when (val result = repository.getHealth()) {
            is ApiResult.Success -> _uiState.update { it.copy(healthStatus = result.data) }
            is ApiResult.Error -> _uiState.update { it.copy(error = result.message) }
        }
        settleLoading()
    }

    private suspend fun fetchSoulState() {
        when (val result = repository.getSoulState()) {
            is ApiResult.Success -> _uiState.update { it.copy(soulState = result.data) }
            is ApiResult.Error -> Unit
        }
        settleLoading()
    }

    private suspend fun fetchUsageStats() {
        when (val result = repository.getUsageStats()) {
            is ApiResult.Success -> _uiState.update { it.copy(usageStats = result.data) }
            is ApiResult.Error -> Unit
        }
        settleLoading()
    }

    private suspend fun fetchGoals() {
        when (val result = repository.getGoals("active")) {
            is ApiResult.Success -> _uiState.update { it.copy(goals = result.data.take(4)) }
            is ApiResult.Error -> Unit
        }
        settleLoading()
    }

    private suspend fun fetchReminders() {
        when (val result = repository.getReminders()) {
            is ApiResult.Success -> _uiState.update { it.copy(reminders = result.data.take(4)) }
            is ApiResult.Error -> Unit
        }
        settleLoading()
    }

    private suspend fun fetchSessions() {
        when (val result = repository.getChatSessions()) {
            is ApiResult.Success -> _uiState.update { it.copy(recentSessions = result.data.take(6)) }
            is ApiResult.Error -> Unit
        }
        settleLoading()
    }

    private fun settleLoading() {
        _uiState.update { current -> current.copy(isLoading = false) }
    }
}
