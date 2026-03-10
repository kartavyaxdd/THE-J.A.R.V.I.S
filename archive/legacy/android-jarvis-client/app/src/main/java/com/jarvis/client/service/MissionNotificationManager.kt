package com.jarvis.client.service

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.R
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class MissionNotificationManager @Inject constructor(
    @ApplicationContext private val context: Context
) {
    companion object {
        private const val CHANNEL_MISSION = "jarvis_mission_updates"
        private const val CHANNEL_ALERTS = "jarvis_alerts"
    }

    init {
        ensureChannels()
    }

    fun notifyMission(title: String, message: String) {
        notify(channelId = CHANNEL_MISSION, title = title, message = message, notificationId = 2101)
    }

    fun notifyAlert(title: String, message: String) {
        notify(channelId = CHANNEL_ALERTS, title = title, message = message, notificationId = 2102)
    }

    private fun notify(channelId: String, title: String, message: String, notificationId: Int) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            return
        }
        val notification = NotificationCompat.Builder(context, channelId)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(title)
            .setContentText(message)
            .setStyle(NotificationCompat.BigTextStyle().bigText(message))
            .setPriority(
                if (channelId == CHANNEL_ALERTS) NotificationCompat.PRIORITY_HIGH else NotificationCompat.PRIORITY_DEFAULT
            )
            .setAutoCancel(true)
            .build()
        NotificationManagerCompat.from(context).notify(notificationId, notification)
    }

    private fun ensureChannels() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val mission = NotificationChannel(
            CHANNEL_MISSION,
            "Mission updates",
            NotificationManager.IMPORTANCE_DEFAULT
        )
        val alerts = NotificationChannel(
            CHANNEL_ALERTS,
            "Jarvis alerts",
            NotificationManager.IMPORTANCE_HIGH
        )
        manager.createNotificationChannel(mission)
        manager.createNotificationChannel(alerts)
    }
}
