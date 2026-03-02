package com.jarvis.client.ui.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.BuildConfig
import com.jarvis.client.data.local.PreferencesManager
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import java.util.UUID
import javax.inject.Inject

data class SettingsUiState(
    val baseUrl: String = BuildConfig.BASE_URL,
    val wakeWordEnabled: Boolean = false,
    val biometricEnabled: Boolean = true,
    val autoLockMinutes: Int = 5,
    val deviceId: String = ""
)

@HiltViewModel
class SettingsViewModel @Inject constructor(
    private val preferencesManager: PreferencesManager
) : ViewModel() {
    
    private val _uiState = MutableStateFlow(SettingsUiState())
    val uiState: StateFlow<SettingsUiState> = _uiState.asStateFlow()
    
    fun loadSettings() {
        viewModelScope.launch {
            launch {
                preferencesManager.baseUrl.collect { url ->
                    _uiState.update { it.copy(baseUrl = url) }
                }
            }
            launch {
                preferencesManager.wakeWordEnabled.collect { enabled ->
                    _uiState.update { it.copy(wakeWordEnabled = enabled) }
                }
            }
            launch {
                preferencesManager.biometricEnabled.collect { enabled ->
                    _uiState.update { it.copy(biometricEnabled = enabled) }
                }
            }
            launch {
                preferencesManager.autoLockMinutes.collect { minutes ->
                    _uiState.update { it.copy(autoLockMinutes = minutes) }
                }
            }
            launch {
                preferencesManager.deviceId.collect { id ->
                    val deviceId = id ?: UUID.randomUUID().toString().also { newId ->
                        preferencesManager.setDeviceId(newId)
                    }
                    _uiState.update { it.copy(deviceId = deviceId) }
                }
            }
        }
    }
    
    fun setBaseUrl(url: String) {
        viewModelScope.launch {
            preferencesManager.setBaseUrl(url)
        }
    }
    
    fun setWakeWordEnabled(enabled: Boolean) {
        viewModelScope.launch {
            preferencesManager.setWakeWordEnabled(enabled)
        }
    }
    
    fun setBiometricEnabled(enabled: Boolean) {
        viewModelScope.launch {
            preferencesManager.setBiometricEnabled(enabled)
        }
    }
    
    fun setAutoLockMinutes(minutes: Int) {
        viewModelScope.launch {
            preferencesManager.setAutoLockMinutes(minutes)
        }
    }
    
    fun logout() {
        viewModelScope.launch {
            preferencesManager.setAuthToken(null)
            preferencesManager.setPinHash(null)
            preferencesManager.setAuthenticated(false)
            preferencesManager.setSessionId(null)
        }
    }
}
