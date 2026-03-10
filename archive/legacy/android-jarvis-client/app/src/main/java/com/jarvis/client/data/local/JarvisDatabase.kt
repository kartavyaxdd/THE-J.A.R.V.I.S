package com.jarvis.client.data.local

import androidx.room.*
import kotlinx.coroutines.flow.Flow

@Entity(tableName = "chat_messages")
data class ChatMessageEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val sessionId: String,
    val role: String,
    val content: String,
    val timestamp: Long = System.currentTimeMillis(),
    val isSynced: Boolean = true
)

@Entity(tableName = "pending_messages")
data class PendingMessageEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val sessionId: String?,
    val message: String,
    val isRealtime: Boolean = false,
    val createdAt: Long = System.currentTimeMillis(),
    val retryCount: Int = 0
)

@Entity(tableName = "finance_logs")
data class FinanceLogEntity(
    @PrimaryKey val id: String,
    val amount: Double,
    val category: String,
    val description: String,
    val date: String,
    val source: String?,
    val isSynced: Boolean = true
)

@Dao
interface ChatMessageDao {
    @Query("SELECT * FROM chat_messages WHERE sessionId = :sessionId ORDER BY timestamp ASC")
    fun getMessagesBySession(sessionId: String): Flow<List<ChatMessageEntity>>
    
    @Query("SELECT * FROM chat_messages ORDER BY timestamp DESC LIMIT :limit")
    fun getRecentMessages(limit: Int = 100): Flow<List<ChatMessageEntity>>
    
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(message: ChatMessageEntity)
    
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertAll(messages: List<ChatMessageEntity>)
    
    @Query("DELETE FROM chat_messages WHERE sessionId = :sessionId")
    suspend fun deleteBySession(sessionId: String)
    
    @Query("DELETE FROM chat_messages")
    suspend fun deleteAll()
}

@Dao
interface PendingMessageDao {
    @Query("SELECT * FROM pending_messages ORDER BY createdAt ASC")
    fun getAllPending(): Flow<List<PendingMessageEntity>>
    
    @Query("SELECT * FROM pending_messages ORDER BY createdAt ASC LIMIT 1")
    suspend fun getNextPending(): PendingMessageEntity?
    
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(message: PendingMessageEntity)
    
    @Update
    suspend fun update(message: PendingMessageEntity)
    
    @Delete
    suspend fun delete(message: PendingMessageEntity)
    
    @Query("DELETE FROM pending_messages WHERE id = :id")
    suspend fun deleteById(id: Long)
    
    @Query("DELETE FROM pending_messages")
    suspend fun deleteAll()
}

@Dao
interface FinanceLogDao {
    @Query("SELECT * FROM finance_logs ORDER BY date DESC")
    fun getAllLogs(): Flow<List<FinanceLogEntity>>
    
    @Query("SELECT * FROM finance_logs WHERE date LIKE :monthPattern ORDER BY date DESC")
    fun getLogsByMonth(monthPattern: String): Flow<List<FinanceLogEntity>>
    
    @Query("SELECT * FROM finance_logs WHERE isSynced = 0")
    suspend fun getUnsyncedLogs(): List<FinanceLogEntity>
    
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(log: FinanceLogEntity)
    
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertAll(logs: List<FinanceLogEntity>)
    
    @Update
    suspend fun update(log: FinanceLogEntity)
    
    @Delete
    suspend fun delete(log: FinanceLogEntity)
    
    @Query("DELETE FROM finance_logs")
    suspend fun deleteAll()
}

@Database(
    entities = [ChatMessageEntity::class, PendingMessageEntity::class, FinanceLogEntity::class],
    version = 1,
    exportSchema = false
)
abstract class JarvisDatabase : RoomDatabase() {
    abstract fun chatMessageDao(): ChatMessageDao
    abstract fun pendingMessageDao(): PendingMessageDao
    abstract fun financeLogDao(): FinanceLogDao
}
