package com.jarvis.newfrontend;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;

import androidx.core.app.NotificationCompat;

public class JarvisCallForegroundService extends Service {
    public static final String ACTION_START = "com.jarvis.newfrontend.START_CALL_FOREGROUND";
    public static final String ACTION_STOP = "com.jarvis.newfrontend.STOP_CALL_FOREGROUND";
    private static final String CHANNEL_ID = "jarvis_call_channel";
    private static final int NOTIFICATION_ID = 6201;

    @Override
    public void onCreate() {
        super.onCreate();
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent != null ? intent.getAction() : null;
        if (ACTION_STOP.equals(action)) {
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
            return START_NOT_STICKY;
        }

        String contentTitle = intent != null && intent.getStringExtra("title") != null
            ? intent.getStringExtra("title")
            : "JARVIS Call";
        String contentText = intent != null && intent.getStringExtra("status") != null
            ? intent.getStringExtra("status")
            : "Maintaining the active Jarvis call session";
        String actionLabel = intent != null && intent.getStringExtra("actionLabel") != null
            ? intent.getStringExtra("actionLabel")
            : "Hang up";
        startForeground(NOTIFICATION_ID, buildNotification(contentTitle, contentText, actionLabel));
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID,
                "Jarvis Calls",
                NotificationManager.IMPORTANCE_HIGH
            );
            channel.setDescription("Foreground call handling for Jarvis Android calls");
            NotificationManager manager = getSystemService(NotificationManager.class);
            if (manager != null) {
                manager.createNotificationChannel(channel);
            }
        }
    }

    private Notification buildNotification(String contentTitle, String contentText, String actionLabel) {
        Intent openAppIntent = new Intent(this, MainActivity.class);
        PendingIntent contentIntent = PendingIntent.getActivity(
            this,
            0,
            openAppIntent,
            PendingIntent.FLAG_IMMUTABLE
        );

        Intent stopIntent = new Intent(this, JarvisCallForegroundService.class);
        stopIntent.setAction(ACTION_STOP);
        PendingIntent stopPendingIntent = PendingIntent.getService(
            this,
            1,
            stopIntent,
            PendingIntent.FLAG_IMMUTABLE
        );

        return new NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle(contentTitle)
            .setContentText(contentText)
            .setSmallIcon(android.R.drawable.sym_call_incoming)
            .setContentIntent(contentIntent)
            .addAction(android.R.drawable.ic_menu_close_clear_cancel, actionLabel, stopPendingIntent)
            .setOngoing(true)
            .setCategory(NotificationCompat.CATEGORY_CALL)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .build();
    }
}
