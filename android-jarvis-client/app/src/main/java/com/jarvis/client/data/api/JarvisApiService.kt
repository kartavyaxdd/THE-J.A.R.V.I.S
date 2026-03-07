package com.jarvis.client.data.api

import com.jarvis.client.data.model.*
import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.*
import retrofit2.http.Streaming

interface JarvisApiService {
    
    // Health
    @GET("health")
    suspend fun getHealth(): Response<HealthResponse>
    
    @GET("health/deep")
    suspend fun getDeepHealth(): Response<Map<String, Any>>
    
    // Auth
    @GET("auth/status")
    suspend fun getAuthStatus(): Response<AuthStatusResponse>
    
    @POST("auth/login")
    suspend fun login(@Body request: LoginRequest): Response<LoginResponse>
    
    @GET("auth/verify")
    suspend fun verifyAuth(): Response<AuthVerifyResponse>
    
    @POST("auth/cross-device")
    suspend fun crossDeviceUnlock(@Body request: CrossDeviceRequest): Response<CrossDeviceResponse>
    
    @GET("auth/cross-device-status")
    suspend fun getCrossDeviceStatus(): Response<CrossDeviceStatusResponse>
    
    // Chat
    @POST("chat")
    suspend fun chat(@Body request: ChatRequest): Response<ChatResponse>
    
    @POST("chat/realtime")
    suspend fun chatRealtime(@Body request: ChatRequest): Response<ChatResponse>
    
    @GET("chat/sessions")
    suspend fun getChatSessions(): Response<List<ChatSession>>
    
    @GET("chat/history/{sessionId}")
    suspend fun getChatHistory(@Path("sessionId") sessionId: String): Response<ChatHistory>
    
    // Agent
    @POST("agent/execute")
    suspend fun executeAgent(@Body request: AgentRequest): Response<AgentResponse>

    @Streaming
    @POST("agent/stream")
    suspend fun streamAgent(@Body request: AgentRequest): Response<ResponseBody>
    
    // Soul
    @GET("soul/state")
    suspend fun getSoulState(): Response<SoulStateResponse>
    
    @GET("soul/learnings")
    suspend fun getLearnings(): Response<LearningJournalResponse>
    
    @GET("soul/introspection")
    suspend fun getIntrospection(): Response<IntrospectionResponse>
    
    // Reminders
    @GET("reminders")
    suspend fun getReminders(): Response<List<Reminder>>
    
    @POST("reminders")
    suspend fun createReminder(@Body request: CreateReminderRequest): Response<Reminder>
    
    @DELETE("reminders/{id}")
    suspend fun deleteReminder(@Path("id") id: String): Response<Map<String, Boolean>>
    
    @GET("reminders/check")
    suspend fun checkReminders(): Response<List<Reminder>>
    
    // Goals
    @GET("goals")
    suspend fun getGoals(@Query("status") status: String? = null): Response<GoalListResponse>
    
    @POST("goals")
    suspend fun createGoal(@Body request: CreateGoalRequest): Response<Goal>
    
    @GET("goals/{id}")
    suspend fun getGoal(@Path("id") id: String): Response<Goal>
    
    @PATCH("goals/{id}")
    suspend fun updateGoal(@Path("id") id: String, @Body request: UpdateGoalRequest): Response<Goal>
    
    @DELETE("goals/{id}")
    suspend fun deleteGoal(@Path("id") id: String): Response<Map<String, Boolean>>
    
    @POST("goals/{goalId}/milestones/{milestoneId}/complete")
    suspend fun completeMilestone(
        @Path("goalId") goalId: String,
        @Path("milestoneId") milestoneId: String
    ): Response<Goal>
    
    @POST("goals/{id}/notes")
    suspend fun addGoalNote(@Path("id") id: String, @Body request: AddNoteRequest): Response<Goal>
    
    // Finance
    @GET("finance/expenses")
    suspend fun getExpenses(
        @Query("month") month: String? = null,
        @Query("category") category: String? = null
    ): Response<List<Expense>>
    
    @POST("finance/expenses")
    suspend fun addExpense(@Body request: AddExpenseRequest): Response<Expense>
    
    @DELETE("finance/expenses/{id}")
    suspend fun deleteExpense(@Path("id") id: String): Response<Map<String, Boolean>>
    
    @GET("finance/budgets")
    suspend fun getBudgets(@Query("month") month: String? = null): Response<List<Budget>>
    
    @POST("finance/budgets")
    suspend fun setBudget(@Body request: SetBudgetRequest): Response<Budget>
    
    @GET("finance/breakdown")
    suspend fun getBreakdown(@Query("month") month: String): Response<MonthlyBreakdown>
    
    @GET("finance/alerts")
    suspend fun getAlerts(@Query("month") month: String? = null): Response<List<SpendingAlert>>
    
    @GET("finance/trends")
    suspend fun getTrends(@Query("months") months: Int = 6): Response<List<SpendingTrend>>
    
    @GET("finance/categories")
    suspend fun getCategories(): Response<List<String>>
    
    // Settings
    @GET("settings")
    suspend fun getSettings(): Response<SettingsResponse>
    
    @POST("settings")
    suspend fun updateSettings(@Body settings: Map<String, Any>): Response<SettingsResponse>
    
    // Voice
    @GET("voice/status")
    suspend fun getVoiceStatus(): Response<VoiceStatusResponse>
    
    @POST("voice/start")
    suspend fun startVoice(): Response<Map<String, Any>>
    
    @POST("voice/stop")
    suspend fun stopVoice(): Response<Map<String, Any>>
    
    // Stats
    @GET("stats/usage")
    suspend fun getUsageStats(): Response<UsageStats>
}
