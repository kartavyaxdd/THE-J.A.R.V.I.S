package com.jarvis.client.service

import android.content.Context
import androidx.hilt.work.HiltWorker
import androidx.work.*
import com.jarvis.client.data.local.PendingMessageDao
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import java.util.concurrent.TimeUnit

@HiltWorker
class SyncWorker @AssistedInject constructor(
    @Assisted context: Context,
    @Assisted workerParams: WorkerParameters,
    private val repository: JarvisRepository,
    private val pendingMessageDao: PendingMessageDao
) : CoroutineWorker(context, workerParams) {
    
    companion object {
        const val WORK_NAME = "jarvis_sync_worker"
        const val MAX_RETRIES = 5
        
        fun enqueue(context: Context) {
            val constraints = Constraints.Builder()
                .setRequiredNetworkType(NetworkType.CONNECTED)
                .build()
            
            val request = OneTimeWorkRequestBuilder<SyncWorker>()
                .setConstraints(constraints)
                .setBackoffCriteria(
                    BackoffPolicy.EXPONENTIAL,
                    WorkRequest.MIN_BACKOFF_MILLIS,
                    TimeUnit.MILLISECONDS
                )
                .build()
            
            WorkManager.getInstance(context)
                .enqueueUniqueWork(
                    WORK_NAME,
                    ExistingWorkPolicy.REPLACE,
                    request
                )
        }
        
        fun enqueuePeriodic(context: Context) {
            val constraints = Constraints.Builder()
                .setRequiredNetworkType(NetworkType.CONNECTED)
                .build()
            
            val request = PeriodicWorkRequestBuilder<SyncWorker>(
                15, TimeUnit.MINUTES
            )
                .setConstraints(constraints)
                .build()
            
            WorkManager.getInstance(context)
                .enqueueUniquePeriodicWork(
                    "${WORK_NAME}_periodic",
                    ExistingPeriodicWorkPolicy.KEEP,
                    request
                )
        }
    }
    
    override suspend fun doWork(): Result {
        return try {
            // Process pending messages
            var processed = 0
            var failed = 0
            
            while (true) {
                val pending = pendingMessageDao.getNextPending() ?: break
                
                if (pending.retryCount >= MAX_RETRIES) {
                    // Give up on this message
                    pendingMessageDao.delete(pending)
                    failed++
                    continue
                }
                
                val result = repository.sendMessage(
                    message = pending.message,
                    sessionId = pending.sessionId,
                    realtime = pending.isRealtime
                )
                
                when (result) {
                    is ApiResult.Success -> {
                        pendingMessageDao.delete(pending)
                        processed++
                    }
                    is ApiResult.Error -> {
                        // Increment retry count
                        pendingMessageDao.update(
                            pending.copy(retryCount = pending.retryCount + 1)
                        )
                        failed++
                    }
                }
            }
            
            if (failed > 0 && processed == 0) {
                Result.retry()
            } else {
                Result.success()
            }
        } catch (e: Exception) {
            Result.retry()
        }
    }
}
