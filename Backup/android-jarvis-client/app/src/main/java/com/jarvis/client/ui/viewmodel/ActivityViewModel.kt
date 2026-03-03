package com.jarvis.client.ui.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.data.api.WebSocketManager
import com.jarvis.client.data.model.*
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import javax.inject.Inject

data class ActivityUiState(
    val isLoading: Boolean = false,
    val healthStatus: HealthResponse? = null,
    val soulState: SoulStateResponse? = null,
    val usageStats: UsageStats? = null,
    val goals: List<Goal> = emptyList(),
    val reminders: List<Reminder> = emptyList(),
    val isWebSocketConnected: Boolean = false,
    val error: String? = null
)

@HiltViewModel
class ActivityViewModel @Inject constructor(
    private val repository: JarvisRepository,
    private val webSocketManager: WebSocketManager
) : ViewModel() {
    
    private val _uiState = MutableStateFlow(ActivityUiState())
    val uiState: StateFlow<ActivityUiState> = _uiState.asStateFlow()
    
    init {
        observeWebSocketStatus()
    }
    
    private fun observeWebSocketStatus() {
        viewModelScope.launch {
            // Simple check for WebSocket connection
            _uiState.update { it.copy(isWebSocketConnected = webSocketManager.isConnected()) }
        }
    }
    
    fun refresh() {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true) }
            
            // Fetch all data in parallel
            launch { fetchHealth() }
            launch { fetchSoulState() }
            launch { fetchUsageStats() }
            launch { fetchGoals() }
            launch { fetchReminders() }
        }
    }
    
    private suspend fun fetchHealth() {
        when (val result = repository.getHealth()) {
            is ApiResult.Success -> {
                _uiState.update { 
                    it.copy(
                        healthStatus = result.data,
                        isLoading = false
                    )
                }
            }
            is ApiResult.Error -> {
                _uiState.update { 
                    it.copy(
                        isLoading = false,
                        error = result.message
                    )
                }
            }
        }
    }
    
    private suspend fun fetchSoulState() {
        when (val result = repository.getSoulState()) {
            is ApiResult.Success -> {
                _uiState.update { it.copy(soulState = result.data) }
            }
            is ApiResult.Error -> {}
        }
    }
    
    private suspend fun fetchUsageStats() {
        when (val result = repository.getUsageStats()) {
            is ApiResult.Success -> {
                _uiState.update { it.copy(usageStats = result.data) }
            }
            is ApiResult.Error -> {}
        }
    }
    
    private suspend fun fetchGoals() {
        when (val result = repository.getGoals("active")) {
            is ApiResult.Success -> {
                _uiState.update { it.copy(goals = result.data) }
            }
            is ApiResult.Error -> {}
        }
    }
    
    private suspend fun fetchReminders() {
        when (val result = repository.getReminders()) {
            is ApiResult.Success -> {
                _uiState.update { it.copy(reminders = result.data) }
            }
            is ApiResult.Error -> {}
        }
    }
}
