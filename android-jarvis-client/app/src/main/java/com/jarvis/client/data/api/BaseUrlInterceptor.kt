package com.jarvis.client.data.api

import com.jarvis.client.data.local.PreferencesManager
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.Interceptor
import okhttp3.Response
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class BaseUrlInterceptor @Inject constructor(
    private val preferencesManager: PreferencesManager
) : Interceptor {

    override fun intercept(chain: Interceptor.Chain): Response {
        val targetBaseUrl = preferencesManager.currentBaseUrl.toHttpUrlOrNull()
            ?: return chain.proceed(chain.request())

        val originalRequest = chain.request()
        val originalUrl = originalRequest.url
        val mergedPathSegments = buildList {
            addAll(targetBaseUrl.pathSegments.filter { it.isNotBlank() })
            addAll(originalUrl.pathSegments.filter { it.isNotBlank() })
        }

        val updatedUrl = originalUrl.newBuilder()
            .scheme(targetBaseUrl.scheme)
            .host(targetBaseUrl.host)
            .port(targetBaseUrl.port)
            .encodedPath("/" + mergedPathSegments.joinToString("/"))
            .build()

        return chain.proceed(
            originalRequest.newBuilder()
                .url(updatedUrl)
                .build()
        )
    }
}
