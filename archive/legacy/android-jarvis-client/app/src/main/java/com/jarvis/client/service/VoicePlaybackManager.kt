package com.jarvis.client.service

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.io.File
import java.util.Base64
import java.util.UUID
import javax.inject.Inject
import javax.inject.Singleton

data class VoicePlaybackTelemetry(
    val queueDepth: Int = 0,
    val isPlaying: Boolean = false,
    val lastSentence: String = "",
    val lastPlaybackStartedAt: Long? = null,
    val lastPlaybackCompletedAt: Long? = null,
    val lastError: String? = null
)

private data class QueuedAudio(
    val audioBase64: String,
    val sentence: String
)

@Singleton
class VoicePlaybackManager @Inject constructor(
    @ApplicationContext private val context: Context
) {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val queue = ArrayDeque<QueuedAudio>()
    private val _telemetry = MutableStateFlow(VoicePlaybackTelemetry())
    val telemetry: StateFlow<VoicePlaybackTelemetry> = _telemetry.asStateFlow()

    private var mediaPlayer: MediaPlayer? = null
    private var currentAudioFile: File? = null

    fun enqueueAudio(audioBase64: String, sentence: String = "") {
        if (audioBase64.isBlank()) {
            _telemetry.update { it.copy(lastError = "Received empty audio payload") }
            return
        }
        scope.launch {
            queue.addLast(QueuedAudio(audioBase64 = audioBase64, sentence = sentence))
            updateQueueDepth()
            if (mediaPlayer == null) {
                playNext()
            }
        }
    }

    fun interrupt(reason: String? = null) {
        scope.launch {
            queue.clear()
            stopCurrentPlayback()
            _telemetry.update {
                it.copy(
                    queueDepth = 0,
                    isPlaying = false,
                    lastError = reason ?: it.lastError
                )
            }
        }
    }

    fun stop() {
        interrupt()
    }

    private suspend fun playNext() {
        val next = queue.removeFirstOrNull()
        updateQueueDepth()
        if (next == null) {
            _telemetry.update { it.copy(isPlaying = false) }
            return
        }

        runCatching {
            val audioBytes = Base64.getDecoder().decode(next.audioBase64)
            val audioFile = File(context.cacheDir, "jarvis_voice_${UUID.randomUUID()}.mp3")
            audioFile.writeBytes(audioBytes)
            currentAudioFile = audioFile

            val player = MediaPlayer().apply {
                setAudioAttributes(
                    AudioAttributes.Builder()
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                        .setUsage(AudioAttributes.USAGE_ASSISTANT)
                        .build()
                )
                setDataSource(audioFile.absolutePath)
                isLooping = false
                setOnCompletionListener {
                    cleanupPlayer(it)
                    _telemetry.update { telemetry ->
                        telemetry.copy(
                            isPlaying = false,
                            lastPlaybackCompletedAt = System.currentTimeMillis()
                        )
                    }
                    scope.launch { playNext() }
                }
                setOnErrorListener { mp, _, extra ->
                    cleanupPlayer(mp)
                    _telemetry.update { telemetry ->
                        telemetry.copy(
                            isPlaying = false,
                            lastError = "Audio playback failed (extra=$extra)",
                            lastPlaybackCompletedAt = System.currentTimeMillis()
                        )
                    }
                    scope.launch { playNext() }
                    true
                }
                prepare()
                start()
            }

            mediaPlayer = player
            _telemetry.update {
                it.copy(
                    queueDepth = queue.size,
                    isPlaying = true,
                    lastSentence = next.sentence,
                    lastPlaybackStartedAt = System.currentTimeMillis(),
                    lastError = null
                )
            }
        }.onFailure { error ->
            cleanupTempFile()
            mediaPlayer = null
            _telemetry.update {
                it.copy(
                    isPlaying = false,
                    lastError = error.message ?: "Failed to decode audio"
                )
            }
            playNext()
        }
    }

    private fun stopCurrentPlayback() {
        mediaPlayer?.let { player ->
            runCatching {
                if (player.isPlaying) {
                    player.stop()
                }
            }
            cleanupPlayer(player)
        }
        mediaPlayer = null
        cleanupTempFile()
    }

    private fun cleanupPlayer(player: MediaPlayer) {
        runCatching { player.reset() }
        runCatching { player.release() }
        if (mediaPlayer === player) {
            mediaPlayer = null
        }
        cleanupTempFile()
    }

    private fun cleanupTempFile() {
        val file = currentAudioFile
        currentAudioFile = null
        if (file != null && file.exists()) {
            runCatching { file.delete() }
        }
    }

    private fun updateQueueDepth() {
        _telemetry.update { it.copy(queueDepth = queue.size) }
    }
}
