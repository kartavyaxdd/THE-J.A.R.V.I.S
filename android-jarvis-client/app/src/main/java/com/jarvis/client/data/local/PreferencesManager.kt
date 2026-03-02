package com.jarvis.client.data.local

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.*
import androidx.datastore.preferences.preferencesDataStore
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton

private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "jarvis_preferences")

@Singleton
class PreferencesManager @Inject constructor(
    @ApplicationContext private val context: Context
) {
    private val dataStore = context.dataStore
    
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
    }
    
    val authToken: Flow<String?> = dataStore.data.map { it[AUTH_TOKEN] }
    val crossDeviceToken: Flow<String?> = dataStore.data.map { it[CROSS_DEVICE_TOKEN] }
    val pinHash: Flow<String?> = dataStore.data.map { it[PIN_HASH] }
    val isAuthenticated: Flow<Boolean> = dataStore.data.map { it[IS_AUTHENTICATED] ?: false }
    val biometricEnabled: Flow<Boolean> = dataStore.data.map { it[BIOMETRIC_ENABLED] ?: true }
    val autoLockMinutes: Flow<Int> = dataStore.data.map { it[AUTO_LOCK_MINUTES] ?: 5 }
    val deviceId: Flow<String?> = dataStore.data.map { 
        it[DEVICE_ID] ?: UUID.randomUUID().toString().also { newId ->
            // Generate and save if not exists
        }
    }
    val sessionId: Flow<String?> = dataStore.data.map { it[SESSION_ID] }
    val baseUrl: Flow<String> = dataStore.data.map { 
        it[BASE_URL] ?: com.jarvis.client.BuildConfig.BASE_URL
    }
    val lastActiveTime: Flow<Long> = dataStore.data.map { it[LAST_ACTIVE_TIME] ?: 0L }
    val wakeWordEnabled: Flow<Boolean> = dataStore.data.map { it[WAKE_WORD_ENABLED] ?: false }
    val ttsVoice: Flow<String> = dataStore.data.map { 
        it[TTS_VOICE] ?: "en-US-AndrewMultilingualNeural" 
    }
    val draftMessage: Flow<String?> = dataStore.data.map { it[DRAFT_MESSAGE] }
    
    suspend fun setAuthToken(token: String?) {
        dataStore.edit { it[AUTH_TOKEN] = token ?: "" }
    }
    
    suspend fun setCrossDeviceToken(token: String?) {
        dataStore.edit { it[CROSS_DEVICE_TOKEN] = token ?: "" }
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
        dataStore.edit { it[BASE_URL] = url }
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
    
    suspend fun clearAll() {
        dataStore.edit { it.clear() }
    }
}
