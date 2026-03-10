package com.jarvis.client.data.api

import com.jarvis.client.data.local.PreferencesManager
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
        val token = preferencesManager.currentAuthToken
        val remoteControlToken = preferencesManager.currentRemoteControlToken
        val newRequest = originalRequest.newBuilder()
            .addHeader("ngrok-skip-browser-warning", "true")
            .addHeader("X-Device-Id", preferencesManager.currentDeviceId)
            .addHeader("X-Device-Name", "Android")
            .apply {
                if (!token.isNullOrEmpty()) {
                    addHeader("X-Auth-Token", token)
                    addHeader("Authorization", "Bearer $token")
                }
                if (!remoteControlToken.isNullOrBlank()) {
                    addHeader("X-Remote-Control-Token", remoteControlToken)
                }
            }
            .build()
        
        return chain.proceed(newRequest)
    }
}
