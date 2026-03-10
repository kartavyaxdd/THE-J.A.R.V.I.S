package com.jarvis.client.data.repository

import com.jarvis.client.data.api.JarvisApiService
import com.jarvis.client.data.local.*
import com.jarvis.client.data.model.*
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flow
import org.json.JSONObject
import javax.inject.Inject
import javax.inject.Singleton

sealed class ApiResult<T> {
    data class Success<T>(val data: T) : ApiResult<T>()
    data class Error<T>(val message: String, val code: Int? = null) : ApiResult<T>()
}

sealed class AgentStreamEvent {
    data class Metadata(val mode: String, val sessionId: String?) : AgentStreamEvent()
    data class Activity(val step: String, val message: String) : AgentStreamEvent()
    data class Chunk(val chunk: String) : AgentStreamEvent()
    data class ClientAction(val action: String, val url: String? = null) : AgentStreamEvent()
    data class Error(val message: String) : AgentStreamEvent()
    data class Done(val sessionId: String?) : AgentStreamEvent()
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
    suspend fun executeAgent(
        message: String,
        sessionId: String?,
        approved: Boolean = true
    ): ApiResult<AgentResponse> = safeApiCall {
        api.executeAgent(AgentRequest(message, sessionId, approved = approved))
    }

    fun streamAgent(
        message: String,
        sessionId: String?,
        approved: Boolean = true
    ): Flow<AgentStreamEvent> = flow {
        val response = api.streamAgent(AgentRequest(message, sessionId, approved = approved))
        if (!response.isSuccessful) {
            val rawError = response.errorBody()?.string().orEmpty()
            val errorMessage = extractErrorMessage(rawError)
                ?: response.message().takeIf { it.isNotBlank() }
                ?: "HTTP ${response.code()}"
            emit(AgentStreamEvent.Error(errorMessage))
            return@flow
        }

        val body = response.body()
        if (body == null) {
            emit(AgentStreamEvent.Error("Empty response body"))
            return@flow
        }

        body.use { responseBody ->
            val source = responseBody.source()
            while (!source.exhausted()) {
                val line = source.readUtf8Line() ?: break
                if (!line.startsWith("data:")) {
                    continue
                }
                val payload = line.removePrefix("data:").trim()
                if (payload.isBlank()) {
                    continue
                }
                emit(parseAgentStreamEvent(payload))
            }
        }
    }

    suspend fun unlockDesktopTrust(): ApiResult<DesktopTrustUnlockResponse> {
        return when (val result = safeApiCall { api.unlockDesktopTrust() }) {
            is ApiResult.Success -> {
                preferencesManager.setRemoteControlToken(result.data.remoteControlToken)
                preferencesManager.setRemoteSessionId(result.data.sessionId)
                ApiResult.Success(result.data)
            }
            is ApiResult.Error -> result
        }
    }

    suspend fun getDesktopTrustStatus(): ApiResult<DesktopTrustStatus> = safeApiCall {
        api.getDesktopTrustStatus()
    }

    suspend fun lockDesktopTrust(): ApiResult<Map<String, Boolean>> {
        return when (val result = safeApiCall { api.lockDesktopTrust() }) {
            is ApiResult.Success -> {
                preferencesManager.setRemoteControlToken(null)
                preferencesManager.setRemoteSessionId(null)
                result
            }
            is ApiResult.Error -> result
        }
    }

    suspend fun createDesktopWatchSession(
        mode: String = "webrtc"
    ): ApiResult<DesktopWatchSessionResponse> {
        return when (val result = safeApiCall {
            api.createDesktopWatchSession(DesktopWatchSessionRequest(mode = mode))
        }) {
            is ApiResult.Success -> {
                preferencesManager.setRemoteControlToken(result.data.remoteControlToken)
                preferencesManager.setRemoteSessionId(result.data.sessionId)
                result
            }
            is ApiResult.Error -> result
        }
    }

    suspend fun getDesktopSnapshot(
        detailLevel: String = "brief",
        includeImage: Boolean = true
    ): ApiResult<DesktopSnapshot> = safeApiCall {
        api.getDesktopSnapshot(detailLevel = detailLevel, includeImage = includeImage)
    }

    suspend fun executeDesktopAgent(
        command: String,
        sessionId: String?,
        includeSnapshot: Boolean = true
    ): ApiResult<DesktopAgentExecuteResponse> = safeApiCall {
        api.executeDesktopAgent(
            DesktopAgentExecuteRequest(
                command = command,
                sessionId = sessionId,
                includeSnapshot = includeSnapshot
            )
        )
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
    suspend fun getGoals(status: String? = null): ApiResult<List<Goal>> {
        return when (val result = safeApiCall { api.getGoals(status) }) {
            is ApiResult.Success -> ApiResult.Success(result.data.goals)
            is ApiResult.Error -> ApiResult.Error(result.message, result.code)
        }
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

    suspend fun getCostControls(): ApiResult<CostControlsStatus> = safeApiCall { api.getCostControls() }

    suspend fun updateCostControls(
        dailyLimit: Double? = null,
        monthlyLimit: Double? = null
    ): ApiResult<CostControlsStatus> = safeApiCall {
        api.updateCostControls(
            CostControlsUpdateRequest(
                dailyLimit = dailyLimit,
                monthlyLimit = monthlyLimit
            )
        )
    }

    // Skills
    suspend fun getSkills(): ApiResult<List<SkillItem>> = safeApiCall { api.getSkills() }

    suspend fun runSkill(skillName: String): ApiResult<Map<String, Any>> = safeApiCall {
        api.runSkill(skillName)
    }

    // Workflows
    suspend fun listWorkflows(limit: Int = 100, offset: Int = 0): ApiResult<WorkflowListResponse> = safeApiCall {
        api.listWorkflows(limit, offset)
    }

    suspend fun createWorkflowFromNaturalLanguage(description: String): ApiResult<WorkflowCreateFromNlResponse> =
        safeApiCall {
            api.createWorkflowFromNaturalLanguage(WorkflowCreateFromNlRequest(description))
        }

    suspend fun createWorkflow(
        name: String,
        description: String?,
        enabled: Boolean,
        tags: List<String>
    ): ApiResult<WorkflowCreateResponse> = safeApiCall {
        api.createWorkflow(
            WorkflowSaveRequest(
                name = name,
                description = description,
                enabled = enabled,
                tags = tags
            )
        )
    }

    suspend fun updateWorkflow(
        workflowId: String,
        name: String,
        description: String?,
        enabled: Boolean,
        tags: List<String>
    ): ApiResult<WorkflowMutationResponse> = safeApiCall {
        api.updateWorkflow(
            workflowId = workflowId,
            request = WorkflowSaveRequest(
                name = name,
                description = description,
                enabled = enabled,
                tags = tags
            )
        )
    }

    suspend fun deleteWorkflow(workflowId: String): ApiResult<WorkflowMutationResponse> = safeApiCall {
        api.deleteWorkflow(workflowId)
    }

    suspend fun executeWorkflow(
        workflowId: String,
        variables: Map<String, Any?> = emptyMap(),
        testMode: Boolean = false
    ): ApiResult<WorkflowExecuteResponse> = safeApiCall {
        api.executeWorkflow(
            workflowId = workflowId,
            request = WorkflowExecuteRequest(
                variables = variables,
                testMode = testMode
            )
        )
    }

    suspend fun getWorkflowExecutions(
        workflowId: String,
        limit: Int = 20
    ): ApiResult<WorkflowExecutionListResponse> = safeApiCall {
        api.getWorkflowExecutions(workflowId, limit)
    }
    
    // Helper
    private suspend fun <T> safeApiCall(call: suspend () -> retrofit2.Response<T>): ApiResult<T> {
        return try {
            val response = call()
            if (response.isSuccessful) {
                response.body()?.let { ApiResult.Success(it) }
                    ?: ApiResult.Error("Empty response body")
            } else {
                val rawError = response.errorBody()?.string().orEmpty()
                val errorMessage = extractErrorMessage(rawError)
                    ?: response.message().takeIf { it.isNotBlank() }
                    ?: "HTTP ${response.code()}"
                ApiResult.Error(errorMessage, response.code())
            }
        } catch (e: Exception) {
            ApiResult.Error(e.message ?: "Unknown error")
        }
    }

    private fun extractErrorMessage(rawError: String): String? {
        if (rawError.isBlank()) return null
        return runCatching {
            val json = JSONObject(rawError)
            when {
                json.has("detail") -> json.optString("detail")
                json.has("error") -> json.optString("error")
                json.has("message") -> json.optString("message")
                else -> null
            }?.takeIf { it.isNotBlank() }
        }.getOrNull() ?: rawError.takeIf { it.isNotBlank() }
    }

    private fun parseAgentStreamEvent(payload: String): AgentStreamEvent {
        return runCatching {
            val json = JSONObject(payload)
            when (json.optString("type")) {
                "activity" -> AgentStreamEvent.Activity(
                    step = json.optString("step"),
                    message = json.optString("message")
                )
                "client_action" -> AgentStreamEvent.ClientAction(
                    action = json.optString("action"),
                    url = json.optString("url").takeIf { it.isNotBlank() }
                )
                "error" -> AgentStreamEvent.Error(
                    json.optString("error").ifBlank { json.optString("message", "Stream error") }
                )
                "metadata" -> AgentStreamEvent.Metadata(
                    mode = json.optString("mode"),
                    sessionId = json.optString("session_id").takeIf { it.isNotBlank() }
                )
                "done" -> AgentStreamEvent.Done(
                    sessionId = json.optString("session_id").takeIf { it.isNotBlank() }
                )
                else -> {
                    if (json.has("chunk")) {
                        AgentStreamEvent.Chunk(
                            json.optString("chunk")
                                .replace("\\n", "\n")
                                .replace("\\r", "\r")
                        )
                    } else {
                        AgentStreamEvent.Error(payload)
                    }
                }
            }
        }.getOrElse {
            AgentStreamEvent.Error(payload)
        }
    }
}
