package com.jarvis.client.data.model

data class CostControlsStatus(
    val todayUsage: Double = 0.0,
    val monthUsage: Double = 0.0,
    val dailyCost: Double = 0.0,
    val dailyLimit: Double = 0.0,
    val dailyPct: Double = 0.0,
    val monthlyCost: Double = 0.0,
    val monthlyLimit: Double = 0.0,
    val monthlyPct: Double = 0.0,
    val overLimit: Boolean = false,
    val downgraded: Boolean = false,
    val today: String = "",
    val month: String = ""
)

data class CostControlsUpdateRequest(
    val dailyLimit: Double? = null,
    val monthlyLimit: Double? = null
)

data class SkillItem(
    val name: String,
    val description: String = "",
    val commandTemplate: String = "",
    val tags: List<String> = emptyList(),
    val createdAt: String? = null,
    val lastUsedAt: String? = null,
    val useCount: Int = 0
)

data class WorkflowListResponse(
    val total: Int = 0,
    val workflows: List<WorkflowSummary> = emptyList()
)

data class WorkflowSummary(
    val id: String,
    val name: String,
    val description: String? = null,
    val enabled: Boolean = true,
    val createdAt: String = "",
    val updatedAt: String = "",
    val steps: List<WorkflowStepSummary> = emptyList(),
    val variables: List<WorkflowVariableDef> = emptyList(),
    val tags: List<String> = emptyList(),
    val lastExecuted: String? = null,
    val executionCount: Int = 0,
    val errorCount: Int = 0
)

data class WorkflowStepSummary(
    val id: String,
    val name: String? = null,
    val description: String? = null,
    val action: WorkflowAction = WorkflowAction(),
    val nextSteps: List<String> = emptyList(),
    val timeoutSeconds: Int? = null,
    val onError: String? = null
)

data class WorkflowAction(
    val type: String = "",
    val params: Map<String, Any?> = emptyMap(),
    val retryOnFail: Boolean = false,
    val maxRetries: Int = 0
)

data class WorkflowVariableDef(
    val name: String,
    val type: String = "string",
    val description: String? = null,
    val default: Any? = null,
    val required: Boolean = false
)

data class WorkflowExecutionListResponse(
    val total: Int = 0,
    val executions: List<WorkflowExecutionSummary> = emptyList()
)

data class WorkflowExecutionSummary(
    val id: String,
    val workflowId: String,
    val status: String = "pending",
    val startedAt: String? = null,
    val finishedAt: String? = null,
    val inputs: Map<String, Any?> = emptyMap(),
    val stepResults: Map<String, Any?> = emptyMap(),
    val durationSeconds: Double? = null,
    val stepsExecuted: Int = 0,
    val stepsTotal: Int = 0,
    val errorMessage: String? = null,
    val errorStepId: String? = null
)

data class WorkflowExecuteRequest(
    val variables: Map<String, Any?> = emptyMap(),
    val testMode: Boolean = false
)

data class WorkflowExecuteResponse(
    val executionId: String,
    val status: String,
    val result: Map<String, Any?> = emptyMap(),
    val error: String? = null,
    val durationSeconds: Double? = null
)

data class WorkflowSaveRequest(
    val name: String,
    val description: String? = null,
    val enabled: Boolean = true,
    val tags: List<String> = emptyList()
)

data class WorkflowCreateResponse(
    val ok: Boolean = false,
    val workflow: WorkflowSummary? = null
)

data class WorkflowMutationResponse(
    val ok: Boolean = false,
    val workflowId: String? = null
)

data class WorkflowCreateFromNlRequest(
    val description: String
)

data class WorkflowCreateFromNlResponse(
    val ok: Boolean = false,
    val workflowId: String? = null,
    val workflow: WorkflowSummary? = null,
    val message: String? = null
)
