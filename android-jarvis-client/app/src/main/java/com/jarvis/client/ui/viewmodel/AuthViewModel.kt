package com.jarvis.client.ui.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.data.local.PreferencesManager
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import java.security.MessageDigest
import javax.inject.Inject

data class AuthState(
    val isLoading: Boolean = true,
    val requiresAuth: Boolean = false,
    val isAuthenticated: Boolean = false,
    val error: String? = null
)

@HiltViewModel
class AuthViewModel @Inject constructor(
    private val repository: JarvisRepository,
    private val preferencesManager: PreferencesManager
) : ViewModel() {
    
    private val _authState = MutableStateFlow(AuthState())
    val authState: StateFlow<AuthState> = _authState.asStateFlow()
    
    private val _isLocked = MutableStateFlow(false)
    val isLocked: StateFlow<Boolean> = _isLocked.asStateFlow()

    init {
        viewModelScope.launch {
            combine(
                preferencesManager.isAuthenticated,
                preferencesManager.authToken
            ) { authenticated, token ->
                authenticated && !token.isNullOrBlank()
            }.distinctUntilChanged().collect { authenticated ->
                _authState.update { state ->
                    if (!state.requiresAuth) state else state.copy(isAuthenticated = authenticated)
                }
            }
        }
    }
    
    fun checkAuthStatus() {
        viewModelScope.launch {
            _authState.update { it.copy(isLoading = true) }
            
            when (val result = repository.getAuthStatus()) {
                is ApiResult.Success -> {
                    val requiresAuth = result.data.required
                    
                    if (requiresAuth) {
                        // Check if we have a valid token
                        when (val verifyResult = repository.verifyAuth()) {
                            is ApiResult.Success -> {
                                preferencesManager.setAuthenticated(verifyResult.data.valid)
                                if (!verifyResult.data.valid) {
                                    preferencesManager.setAuthToken(null)
                                    preferencesManager.setSessionId(null)
                                }
                                _authState.update { 
                                    it.copy(
                                        isLoading = false,
                                        requiresAuth = true,
                                        isAuthenticated = verifyResult.data.valid
                                    )
                                }
                            }
                            is ApiResult.Error -> {
                                _authState.update { 
                                    it.copy(
                                        isLoading = false,
                                        requiresAuth = true,
                                        isAuthenticated = false
                                    )
                                }
                            }
                        }
                    } else {
                        _authState.update { 
                            it.copy(
                                isLoading = false,
                                requiresAuth = false,
                                isAuthenticated = true
                            )
                        }
                        preferencesManager.setAuthenticated(true)
                    }
                }
                is ApiResult.Error -> {
                    _authState.update { 
                        it.copy(
                            isLoading = false,
                            error = result.message
                        )
                    }
                }
            }
        }
    }
    
    fun login(pin: String) {
        viewModelScope.launch {
            _authState.update { it.copy(isLoading = true, error = null) }
            
            when (val result = repository.login(pin)) {
                is ApiResult.Success -> {
                    if (result.data.ok) {
                        result.data.token?.let { token ->
                            preferencesManager.setAuthToken(token)
                        }
                        // Store PIN hash locally for offline unlock
                        val pinHash = hashPin(pin)
                        preferencesManager.setPinHash(pinHash)
                        preferencesManager.setAuthenticated(true)
                        
                        _authState.update { 
                            it.copy(
                                isLoading = false,
                                isAuthenticated = true
                            )
                        }
                        _isLocked.value = false
                    } else {
                        _authState.update { 
                            it.copy(
                                isLoading = false,
                                error = result.data.error ?: "Login failed"
                            )
                        }
                    }
                }
                is ApiResult.Error -> {
                    _authState.update { 
                        it.copy(
                            isLoading = false,
                            error = result.message
                        )
                    }
                }
            }
        }
    }
    
    fun unlockWithPin(pin: String) {
        viewModelScope.launch {
            val storedHash = preferencesManager.pinHash.first()
            val enteredHash = hashPin(pin)
            
            if (storedHash == enteredHash) {
                _isLocked.value = false
                preferencesManager.updateLastActiveTime()
            } else {
                _authState.update { it.copy(error = "Wrong PIN") }
            }
        }
    }
    
    fun unlockWithBiometric() {
        viewModelScope.launch {
            _isLocked.value = false
            preferencesManager.updateLastActiveTime()
        }
    }
    
    fun lock() {
        _isLocked.value = true
    }
    
    fun logout() {
        viewModelScope.launch {
            preferencesManager.setAuthToken(null)
            preferencesManager.setCrossDeviceToken(null)
            preferencesManager.setPinHash(null)
            preferencesManager.setAuthenticated(false)
            preferencesManager.setSessionId(null)
            _authState.update { 
                it.copy(
                    isAuthenticated = false,
                    error = null
                )
            }
        }
    }
    
    private fun hashPin(pin: String): String {
        val md = MessageDigest.getInstance("SHA-256")
        val digest = md.digest("jarvis-v1:$pin".toByteArray())
        return digest.joinToString("") { "%02x".format(it) }
    }
}
