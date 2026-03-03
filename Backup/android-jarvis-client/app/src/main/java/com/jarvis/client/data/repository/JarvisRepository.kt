package com.jarvis.client.data.repository

import com.jarvis.client.data.api.JarvisApiService
import com.jarvis.client.data.local.*
import com.jarvis.client.data.model.*
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import javax.inject.Inject
import javax.inject.Singleton

sealed class ApiResult<T> {
    data class Success<T>(val data: T) : ApiResult<T>()
    data class Error<T>(val message: String, val code: Int? = null) : ApiResult<T>()
}

@Singleton
class JarvisRepository @Inject constructor(
    private val api: JarvisApiService,
    private val chatMessageDao: ChatMessageDao,
    private val pendingMessageDao: PendingMessageDao,
    private val financeLogDao: FinanceLogDao,
    private val preferencesManager: PreferencesManager
) {
    // Auth
    suspend fun getAuthStatus(): ApiResult<AuthStatusResponse> = safeApiCall { api.getAuthStatus() }
    
    suspend fun login(pin: String): ApiResult<LoginResponse> = safeApiCall { 
        api.login(LoginRequest(pin)) 
    }
    
    suspend fun verifyAuth(): ApiResult<AuthVerifyResponse> = safeApiCall { api.verifyAuth() }
    
    suspend fun crossDeviceUnlock(code: String): ApiResult<CrossDeviceResponse> = safeApiCall {
        api.crossDeviceUnlock(CrossDeviceRequest(code))
    }
    
    // Health
    suspend fun getHealth(): ApiResult<HealthResponse> = safeApiCall { api.getHealth() }
    
    // Chat
    suspend fun sendMessage(message: String, sessionId: String?, realtime: Boolean = false): ApiResult<ChatResponse> {
        val request = ChatRequest(message, sessionId)
        return if (realtime) {
            safeApiCall { api.chatRealtime(request) }
        } else {
            safeApiCall { api.chat(request) }
        }
    }
    
    suspend fun getChatSessions(): ApiResult<List<ChatSession>> = safeApiCall { api.getChatSessions() }
    
    suspend fun getChatHistory(sessionId: String): ApiResult<ChatHistory> = safeApiCall { 
        api.getChatHistory(sessionId) 
    }
    
    // Local chat cache
    fun getCachedMessages(sessionId: String): Flow<List<ChatMessageEntity>> = 
        chatMessageDao.getMessagesBySession(sessionId)
    
    suspend fun cacheMessage(sessionId: String, role: String, content: String) {
        chatMessageDao.insert(ChatMessageEntity(
            sessionId = sessionId,
            role = role,
            content = content
        ))
    }
    
    suspend fun cacheMessages(sessionId: String, messages: List<ChatHistoryMessage>) {
        val entities = messages.map { msg ->
            ChatMessageEntity(
                sessionId = sessionId,
                role = msg.role,
                content = msg.content
            )
        }
        chatMessageDao.insertAll(entities)
    }
    
    // Pending messages queue
    suspend fun queueMessage(message: String, sessionId: String?, realtime: Boolean) {
        pendingMessageDao.insert(PendingMessageEntity(
            sessionId = sessionId,
            message = message,
            isRealtime = realtime
        ))
    }
    
    fun getPendingMessages(): Flow<List<PendingMessageEntity>> = pendingMessageDao.getAllPending()
    
    suspend fun getNextPendingMessage(): PendingMessageEntity? = pendingMessageDao.getNextPending()
    
    suspend fun removePendingMessage(message: PendingMessageEntity) = pendingMessageDao.delete(message)
    
    suspend fun updatePendingMessage(message: PendingMessageEntity) = pendingMessageDao.update(message)
    
    // Agent
    suspend fun executeAgent(message: String, sessionId: String?): ApiResult<AgentResponse> = safeApiCall {
        api.executeAgent(AgentRequest(message, sessionId))
    }
    
    // Soul
    suspend fun getSoulState(): ApiResult<SoulStateResponse> = safeApiCall { api.getSoulState() }
    
    suspend fun getLearnings(): ApiResult<LearningJournalResponse> = safeApiCall { api.getLearnings() }
    
    suspend fun getIntrospection(): ApiResult<IntrospectionResponse> = safeApiCall { api.getIntrospection() }
    
    // Reminders
    suspend fun getReminders(): ApiResult<List<Reminder>> = safeApiCall { api.getReminders() }
    
    suspend fun createReminder(message: String, whenStr: String): ApiResult<Reminder> = safeApiCall {
        api.createReminder(CreateReminderRequest(message, whenStr))
    }
    
    suspend fun deleteReminder(id: String): ApiResult<Map<String, Boolean>> = safeApiCall {
        api.deleteReminder(id)
    }
    
    suspend fun checkReminders(): ApiResult<List<Reminder>> = safeApiCall { api.checkReminders() }
    
    // Goals
    suspend fun getGoals(status: String? = null): ApiResult<List<Goal>> = safeApiCall { 
        api.getGoals(status) 
    }
    
    suspend fun createGoal(request: CreateGoalRequest): ApiResult<Goal> = safeApiCall {
        api.createGoal(request)
    }
    
    suspend fun updateGoal(id: String, request: UpdateGoalRequest): ApiResult<Goal> = safeApiCall {
        api.updateGoal(id, request)
    }
    
    suspend fun deleteGoal(id: String): ApiResult<Map<String, Boolean>> = safeApiCall {
        api.deleteGoal(id)
    }
    
    suspend fun completeMilestone(goalId: String, milestoneId: String): ApiResult<Goal> = safeApiCall {
        api.completeMilestone(goalId, milestoneId)
    }
    
    // Finance
    suspend fun getExpenses(month: String? = null, category: String? = null): ApiResult<List<Expense>> = safeApiCall {
        api.getExpenses(month, category)
    }
    
    suspend fun addExpense(text: String? = null, amount: Double? = null, category: String? = null, 
                          description: String? = null, date: String? = null): ApiResult<Expense> = safeApiCall {
        api.addExpense(AddExpenseRequest(text, amount, category, description, date))
    }
    
    suspend fun deleteExpense(id: String): ApiResult<Map<String, Boolean>> = safeApiCall {
        api.deleteExpense(id)
    }
    
    suspend fun getBudgets(month: String? = null): ApiResult<List<Budget>> = safeApiCall {
        api.getBudgets(month)
    }
    
    suspend fun setBudget(category: String, amount: Double, month: String, threshold: Double): ApiResult<Budget> = safeApiCall {
        api.setBudget(SetBudgetRequest(category, amount, month, threshold))
    }
    
    suspend fun getBreakdown(month: String): ApiResult<MonthlyBreakdown> = safeApiCall {
        api.getBreakdown(month)
    }
    
    suspend fun getAlerts(month: String? = null): ApiResult<List<SpendingAlert>> = safeApiCall {
        api.getAlerts(month)
    }
    
    suspend fun getTrends(months: Int = 6): ApiResult<List<SpendingTrend>> = safeApiCall {
        api.getTrends(months)
    }
    
    suspend fun getCategories(): ApiResult<List<String>> = safeApiCall { api.getCategories() }
    
    // Finance local cache
    fun getCachedFinanceLogs(): Flow<List<FinanceLogEntity>> = financeLogDao.getAllLogs()
    
    suspend fun cacheFinanceLog(expense: Expense) {
        financeLogDao.insert(FinanceLogEntity(
            id = expense.id,
            amount = expense.amount,
            category = expense.category,
            description = expense.description,
            date = expense.date,
            source = expense.source
        ))
    }
    
    // Settings
    suspend fun getSettings(): ApiResult<SettingsResponse> = safeApiCall { api.getSettings() }
    
    suspend fun updateSettings(settings: Map<String, Any>): ApiResult<SettingsResponse> = safeApiCall {
        api.updateSettings(settings)
    }
    
    // Voice
    suspend fun getVoiceStatus(): ApiResult<VoiceStatusResponse> = safeApiCall { api.getVoiceStatus() }
    
    // Stats
    suspend fun getUsageStats(): ApiResult<UsageStats> = safeApiCall { api.getUsageStats() }
    
    // Helper
    private suspend fun <T> safeApiCall(call: suspend () -> retrofit2.Response<T>): ApiResult<T> {
        return try {
            val response = call()
            if (response.isSuccessful) {
                response.body()?.let { ApiResult.Success(it) }
                    ?: ApiResult.Error("Empty response body")
            } else {
                ApiResult.Error(response.message(), response.code())
            }
        } catch (e: Exception) {
            ApiResult.Error(e.message ?: "Unknown error")
        }
    }
}
