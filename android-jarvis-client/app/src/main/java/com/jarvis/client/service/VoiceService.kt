package com.jarvis.client.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.jarvis.client.BuildConfig
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.data.api.WebSocketManager
import dagger.hilt.android.AndroidEntryPoint
import kotlinx.coroutines.*
import ai.picovoice.porcupine.*
import javax.inject.Inject

@AndroidEntryPoint
class VoiceService : Service() {
    @Inject
    lateinit var webSocketManager: WebSocketManager
    
    companion object {
        const val CHANNEL_ID = "jarvis_voice_channel"
        const val NOTIFICATION_ID = 1001
        const val SAMPLE_RATE = 16000
        const val FRAME_LENGTH = 512
        
        const val ACTION_START = "com.jarvis.client.START_VOICE"
        const val ACTION_STOP = "com.jarvis.client.STOP_VOICE"
    }
    
    private var porcupine: Porcupine? = null
    private var audioRecord: AudioRecord? = null
    private var isListening = false
    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    
    private var onWakeWordDetected: (() -> Unit)? = null
    private var onAudioData: ((ShortArray) -> Unit)? = null
    
    override fun onCreate() {
        super.onCreate()
        createNotificationChannel()
    }
    
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_START -> {
                startForeground(NOTIFICATION_ID, createNotification())
                startListening()
            }
            ACTION_STOP -> {
                stopListening()
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf()
            }
        }
        return START_STICKY
    }
    
    override fun onBind(intent: Intent?): IBinder? = null
    
    override fun onDestroy() {
        stopListening()
        scope.cancel()
        super.onDestroy()
    }
    
    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "J.A.R.V.I.S Voice",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "Voice assistant listening for wake word"
                setShowBadge(false)
            }
            
            val manager = getSystemService(NotificationManager::class.java)
            manager.createNotificationChannel(channel)
        }
    }
    
    private fun createNotification(): Notification {
        val intent = Intent(this, MainActivity::class.java)
        val pendingIntent = PendingIntent.getActivity(
            this, 0, intent,
            PendingIntent.FLAG_IMMUTABLE
        )
        
        val stopIntent = Intent(this, VoiceService::class.java).apply {
            action = ACTION_STOP
        }
        val stopPendingIntent = PendingIntent.getService(
            this, 1, stopIntent,
            PendingIntent.FLAG_IMMUTABLE
        )
        
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("J.A.R.V.I.S")
            .setContentText("Listening for wake word...")
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentIntent(pendingIntent)
            .addAction(android.R.drawable.ic_media_pause, "Stop", stopPendingIntent)
            .setOngoing(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .build()
    }
    
    private fun startListening() {
        if (isListening) return
        
        scope.launch {
            try {
                initPorcupine()
                initAudioRecord()
                
                isListening = true
                
                val buffer = ShortArray(FRAME_LENGTH)
                
                while (isListening && audioRecord?.recordingState == AudioRecord.RECORDSTATE_RECORDING) {
                    val read = audioRecord?.read(buffer, 0, FRAME_LENGTH) ?: 0
                    
                    if (read > 0) {
                        // Check for wake word
                        porcupine?.let { pv ->
                            val keywordIndex = pv.process(buffer)
                            if (keywordIndex >= 0) {
                                onWakeWordDetected?.invoke()
                            }
                        }
                        
                        // Forward audio data
                        val audioFrame = buffer.copyOf(read)
                        onAudioData?.invoke(audioFrame)
                        if (read > 0) {
                            webSocketManager.sendBinary(shortArrayToByteArray(audioFrame))
                        }
                    }
                }
            } catch (e: Exception) {
                e.printStackTrace()
                stopListening()
            }
        }
    }
    
    private fun initPorcupine() {
        try {
            porcupine = Porcupine.Builder()
                .setAccessKey(BuildConfig.PORCUPINE_ACCESS_KEY)
                .setKeyword(Porcupine.BuiltInKeyword.JARVIS)
                .build(this)
        } catch (e: PorcupineException) {
            e.printStackTrace()
        }
    }
    
    private fun initAudioRecord() {
        val bufferSize = AudioRecord.getMinBufferSize(
            SAMPLE_RATE,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT
        )
        
        audioRecord = AudioRecord(
            MediaRecorder.AudioSource.MIC,
            SAMPLE_RATE,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            bufferSize * 2
        )
        
        audioRecord?.startRecording()
    }
    
    private fun stopListening() {
        isListening = false
        
        audioRecord?.stop()
        audioRecord?.release()
        audioRecord = null
        
        porcupine?.delete()
        porcupine = null
    }
    
    fun setWakeWordCallback(callback: () -> Unit) {
        onWakeWordDetected = callback
    }
    
    fun setAudioDataCallback(callback: (ShortArray) -> Unit) {
        onAudioData = callback
    }

    private fun shortArrayToByteArray(samples: ShortArray): ByteArray {
        val bytes = ByteArray(samples.size * 2)
        samples.forEachIndexed { index, sample ->
            bytes[index * 2] = (sample.toInt() and 0xFF).toByte()
            bytes[index * 2 + 1] = ((sample.toInt() shr 8) and 0xFF).toByte()
        }
        return bytes
    }
}
