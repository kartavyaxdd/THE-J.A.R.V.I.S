package com.jarvis.client.data.api

import com.jarvis.client.BuildConfig
import com.jarvis.client.data.local.PreferencesManager
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import okhttp3.Interceptor
import okhttp3.Response
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class AuthInterceptor @Inject constructor(
    private val preferencesManager: PreferencesManager
) : Interceptor {
    
    override fun intercept(chain: Interceptor.Chain): Response {
        val originalRequest = chain.request()
        
        val token = runBlocking { preferencesManager.authToken.first() }
        
        val newRequest = originalRequest.newBuilder()
            .addHeader("ngrok-skip-browser-warning", "true")
            .addHeader("X-Device-Id", getDeviceId())
            .addHeader("X-Device-Name", "Android")
            .apply {
                if (!token.isNullOrEmpty()) {
                    addHeader("X-Auth-Token", token)
                }
            }
            .build()
        
        return chain.proceed(newRequest)
    }
    
    private fun getDeviceId(): String {
        return runBlocking { preferencesManager.deviceId.first() } ?: "android_default"
    }
}
