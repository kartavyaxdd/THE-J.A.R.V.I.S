package com.jarvis.client.data.activity

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton

enum class ActivityFeedStatus {
    INFO,
    SUCCESS,
    WARNING,
    ERROR
}

data class ActivityFeedEntry(
    val id: String = UUID.randomUUID().toString(),
    val source: String,
    val title: String,
    val detail: String = "",
    val status: ActivityFeedStatus = ActivityFeedStatus.INFO,
    val timestamp: Long = System.currentTimeMillis()
)

@Singleton
class ActivityFeedStore @Inject constructor() {
    private val _entries = MutableStateFlow<List<ActivityFeedEntry>>(emptyList())
    val entries: StateFlow<List<ActivityFeedEntry>> = _entries.asStateFlow()

    fun record(
        source: String,
        title: String,
        detail: String = "",
        status: ActivityFeedStatus = ActivityFeedStatus.INFO
    ) {
        val entry = ActivityFeedEntry(
            source = source,
            title = title,
            detail = detail,
            status = status
        )
        _entries.value = (listOf(entry) + _entries.value).take(50)
    }
}
