package com.jarvis.client.data.local

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.*
import androidx.datastore.preferences.preferencesDataStore
import com.jarvis.client.BuildConfig
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton

private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "jarvis_preferences")

@Singleton
class PreferencesManager @Inject constructor(
    @ApplicationContext private val context: Context
) {
    private val dataStore = context.dataStore
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val generatedDeviceId = UUID.randomUUID().toString()
    
    companion object {
        private val AUTH_TOKEN = stringPreferencesKey("auth_token")
        private val CROSS_DEVICE_TOKEN = stringPreferencesKey("cross_device_token")
        private val PIN_HASH = stringPreferencesKey("pin_hash")
        private val IS_AUTHENTICATED = booleanPreferencesKey("is_authenticated")
        private val BIOMETRIC_ENABLED = booleanPreferencesKey("biometric_enabled")
        private val AUTO_LOCK_MINUTES = intPreferencesKey("auto_lock_minutes")
        private val DEVICE_ID = stringPreferencesKey("device_id")
        private val SESSION_ID = stringPreferencesKey("session_id")
        private val BASE_URL = stringPreferencesKey("base_url")
        private val LAST_ACTIVE_TIME = longPreferencesKey("last_active_time")
        private val WAKE_WORD_ENABLED = booleanPreferencesKey("wake_word_enabled")
        private val TTS_VOICE = stringPreferencesKey("tts_voice")
        private val DRAFT_MESSAGE = stringPreferencesKey("draft_message")
        private val REMOTE_CONTROL_TOKEN = stringPreferencesKey("remote_control_token")
        private val REMOTE_SESSION_ID = stringPreferencesKey("remote_session_id")
    }
    
    private val _authToken = MutableStateFlow<String?>(null)
    val authToken: StateFlow<String?> = _authToken.asStateFlow()

    private val _crossDeviceToken = MutableStateFlow<String?>(null)
    val crossDeviceToken: StateFlow<String?> = _crossDeviceToken.asStateFlow()

    private val _pinHash = MutableStateFlow<String?>(null)
    val pinHash: StateFlow<String?> = _pinHash.asStateFlow()

    private val _isAuthenticated = MutableStateFlow(false)
    val isAuthenticated: StateFlow<Boolean> = _isAuthenticated.asStateFlow()

    private val _biometricEnabled = MutableStateFlow(true)
    val biometricEnabled: StateFlow<Boolean> = _biometricEnabled.asStateFlow()

    private val _autoLockMinutes = MutableStateFlow(5)
    val autoLockMinutes: StateFlow<Int> = _autoLockMinutes.asStateFlow()

    private val _deviceId = MutableStateFlow("")
    val deviceId: StateFlow<String> = _deviceId.asStateFlow()

    private val _sessionId = MutableStateFlow<String?>(null)
    val sessionId: StateFlow<String?> = _sessionId.asStateFlow()

    private val _baseUrl = MutableStateFlow(normalizeBaseUrl(BuildConfig.BASE_URL))
    val baseUrl: StateFlow<String> = _baseUrl.asStateFlow()

    private val _lastActiveTime = MutableStateFlow(0L)
    val lastActiveTime: StateFlow<Long> = _lastActiveTime.asStateFlow()

    private val _wakeWordEnabled = MutableStateFlow(false)
    val wakeWordEnabled: StateFlow<Boolean> = _wakeWordEnabled.asStateFlow()

    private val _ttsVoice = MutableStateFlow("en-US-AndrewMultilingualNeural")
    val ttsVoice: StateFlow<String> = _ttsVoice.asStateFlow()

    private val _draftMessage = MutableStateFlow<String?>(null)
    val draftMessage: StateFlow<String?> = _draftMessage.asStateFlow()

    private val _remoteControlToken = MutableStateFlow<String?>(null)
    val remoteControlToken: StateFlow<String?> = _remoteControlToken.asStateFlow()

    private val _remoteSessionId = MutableStateFlow<String?>(null)
    val remoteSessionId: StateFlow<String?> = _remoteSessionId.asStateFlow()

    val currentAuthToken: String?
        get() = _authToken.value

    val currentDeviceId: String
        get() = _deviceId.value.ifBlank { generatedDeviceId }

    val currentBaseUrl: String
        get() = _baseUrl.value

    val currentRemoteControlToken: String?
        get() = _remoteControlToken.value

    val currentRemoteSessionId: String?
        get() = _remoteSessionId.value

    init {
        scope.launch {
            ensureDeviceId()
            dataStore.data.collect { prefs ->
                _authToken.value = prefs[AUTH_TOKEN]?.takeIf { it.isNotBlank() }
                _crossDeviceToken.value = prefs[CROSS_DEVICE_TOKEN]?.takeIf { it.isNotBlank() }
                _pinHash.value = prefs[PIN_HASH]
                _isAuthenticated.value = prefs[IS_AUTHENTICATED] ?: false
                _biometricEnabled.value = prefs[BIOMETRIC_ENABLED] ?: true
                _autoLockMinutes.value = prefs[AUTO_LOCK_MINUTES] ?: 5
                _deviceId.value = prefs[DEVICE_ID] ?: generatedDeviceId
                _sessionId.value = prefs[SESSION_ID]
                _baseUrl.value = normalizeBaseUrl(prefs[BASE_URL] ?: BuildConfig.BASE_URL)
                _lastActiveTime.value = prefs[LAST_ACTIVE_TIME] ?: 0L
                _wakeWordEnabled.value = prefs[WAKE_WORD_ENABLED] ?: false
                _ttsVoice.value = prefs[TTS_VOICE] ?: "en-US-AndrewMultilingualNeural"
                _draftMessage.value = prefs[DRAFT_MESSAGE]
                _remoteControlToken.value = prefs[REMOTE_CONTROL_TOKEN]?.takeIf { it.isNotBlank() }
                _remoteSessionId.value = prefs[REMOTE_SESSION_ID]?.takeIf { it.isNotBlank() }
            }
        }
    }
    
    suspend fun setAuthToken(token: String?) {
        dataStore.edit {
            if (token.isNullOrBlank()) it.remove(AUTH_TOKEN)
            else it[AUTH_TOKEN] = token
        }
    }
    
    suspend fun setCrossDeviceToken(token: String?) {
        dataStore.edit {
            if (token.isNullOrBlank()) it.remove(CROSS_DEVICE_TOKEN)
            else it[CROSS_DEVICE_TOKEN] = token
        }
    }
    
    suspend fun setPinHash(hash: String?) {
        dataStore.edit { 
            if (hash != null) it[PIN_HASH] = hash
            else it.remove(PIN_HASH)
        }
    }
    
    suspend fun setAuthenticated(authenticated: Boolean) {
        dataStore.edit { it[IS_AUTHENTICATED] = authenticated }
    }
    
    suspend fun setBiometricEnabled(enabled: Boolean) {
        dataStore.edit { it[BIOMETRIC_ENABLED] = enabled }
    }
    
    suspend fun setAutoLockMinutes(minutes: Int) {
        dataStore.edit { it[AUTO_LOCK_MINUTES] = minutes }
    }
    
    suspend fun setDeviceId(id: String) {
        dataStore.edit { it[DEVICE_ID] = id }
    }
    
    suspend fun setSessionId(id: String?) {
        dataStore.edit { 
            if (id != null) it[SESSION_ID] = id
            else it.remove(SESSION_ID)
        }
    }
    
    suspend fun setBaseUrl(url: String) {
        dataStore.edit { it[BASE_URL] = normalizeBaseUrl(url) }
    }
    
    suspend fun updateLastActiveTime() {
        dataStore.edit { it[LAST_ACTIVE_TIME] = System.currentTimeMillis() }
    }
    
    suspend fun setWakeWordEnabled(enabled: Boolean) {
        dataStore.edit { it[WAKE_WORD_ENABLED] = enabled }
    }
    
    suspend fun setTtsVoice(voice: String) {
        dataStore.edit { it[TTS_VOICE] = voice }
    }
    
    suspend fun setDraftMessage(message: String?) {
        dataStore.edit { 
            if (message != null) it[DRAFT_MESSAGE] = message
            else it.remove(DRAFT_MESSAGE)
        }
    }

    suspend fun setRemoteControlToken(token: String?) {
        dataStore.edit {
            if (token.isNullOrBlank()) it.remove(REMOTE_CONTROL_TOKEN)
            else it[REMOTE_CONTROL_TOKEN] = token
        }
    }

    suspend fun setRemoteSessionId(sessionId: String?) {
        dataStore.edit {
            if (sessionId.isNullOrBlank()) it.remove(REMOTE_SESSION_ID)
            else it[REMOTE_SESSION_ID] = sessionId
        }
    }
    
    suspend fun clearAll() {
        dataStore.edit { it.clear() }
    }

    private suspend fun ensureDeviceId() {
        val storedId = dataStore.data.first()[DEVICE_ID]
        if (storedId.isNullOrBlank()) {
            dataStore.edit { prefs ->
                prefs[DEVICE_ID] = generatedDeviceId
            }
        }
    }

    private fun normalizeBaseUrl(url: String?): String {
        val candidate = url?.trim().orEmpty().removeSuffix("/")
        return if (candidate.isBlank()) BuildConfig.BASE_URL.removeSuffix("/") else candidate
    }
}
