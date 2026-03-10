package com.jarvis.client.ui.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.data.model.WorkflowExecutionSummary
import com.jarvis.client.data.model.WorkflowSummary
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import javax.inject.Inject

data class WorkflowsUiState(
    val isLoading: Boolean = false,
    val workflows: List<WorkflowSummary> = emptyList(),
    val selectedWorkflowId: String? = null,
    val executions: List<WorkflowExecutionSummary> = emptyList(),
    val creatingFromNl: Boolean = false,
    val savingWorkflowId: String? = null,
    val runningWorkflowId: String? = null,
    val deletingWorkflowId: String? = null,
    val error: String? = null,
    val successMessage: String? = null
)

@HiltViewModel
class WorkflowsViewModel @Inject constructor(
    private val repository: JarvisRepository
) : ViewModel() {

    private val _uiState = MutableStateFlow(WorkflowsUiState())
    val uiState: StateFlow<WorkflowsUiState> = _uiState.asStateFlow()

    init {
        refresh()
    }

    fun refresh() {
        viewModelScope.launch {
            val selectedWorkflowId = _uiState.value.selectedWorkflowId
            _uiState.update { it.copy(isLoading = true, error = null) }
            when (val result = repository.listWorkflows()) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            isLoading = false,
                            workflows = result.data.workflows,
                            error = null
                        )
                    }
                    if (!selectedWorkflowId.isNullOrBlank()) {
                        loadExecutions(selectedWorkflowId)
                    }
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(isLoading = false, error = result.message) }
                }
            }
        }
    }

    fun createFromNaturalLanguage(description: String) {
        if (description.isBlank()) return
        viewModelScope.launch {
            _uiState.update { it.copy(creatingFromNl = true, error = null, successMessage = null) }
            when (val result = repository.createWorkflowFromNaturalLanguage(description)) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            creatingFromNl = false,
                            successMessage = result.data.message ?: "Workflow created"
                        )
                    }
                    refresh()
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(creatingFromNl = false, error = result.message) }
                }
            }
        }
    }

    fun saveWorkflow(
        workflowId: String?,
        name: String,
        description: String,
        enabled: Boolean,
        tagsInput: String
    ) {
        val cleanName = name.trim()
        if (cleanName.isBlank()) {
            _uiState.update { it.copy(error = "Workflow name is required") }
            return
        }
        val tags = tagsInput.split(",").map { it.trim() }.filter { it.isNotBlank() }
        viewModelScope.launch {
            _uiState.update {
                it.copy(
                    savingWorkflowId = workflowId ?: "__new__",
                    error = null,
                    successMessage = null
                )
            }
            val result = if (workflowId.isNullOrBlank()) {
                repository.createWorkflow(
                    name = cleanName,
                    description = description.trim().ifBlank { null },
                    enabled = enabled,
                    tags = tags
                )
            } else {
                repository.updateWorkflow(
                    workflowId = workflowId,
                    name = cleanName,
                    description = description.trim().ifBlank { null },
                    enabled = enabled,
                    tags = tags
                )
            }
            when (result) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            savingWorkflowId = null,
                            successMessage = if (workflowId.isNullOrBlank()) {
                                "Workflow created"
                            } else {
                                "Workflow updated"
                            }
                        )
                    }
                    refresh()
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(savingWorkflowId = null, error = result.message) }
                }
            }
        }
    }

    fun toggleWorkflowEnabled(workflow: WorkflowSummary) {
        saveWorkflow(
            workflowId = workflow.id,
            name = workflow.name,
            description = workflow.description.orEmpty(),
            enabled = !workflow.enabled,
            tagsInput = workflow.tags.joinToString(", ")
        )
    }

    fun deleteWorkflow(workflowId: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(deletingWorkflowId = workflowId, error = null, successMessage = null) }
            when (val result = repository.deleteWorkflow(workflowId)) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            deletingWorkflowId = null,
                            selectedWorkflowId = if (it.selectedWorkflowId == workflowId) null else it.selectedWorkflowId,
                            executions = if (it.selectedWorkflowId == workflowId) emptyList() else it.executions,
                            successMessage = "Workflow deleted"
                        )
                    }
                    refresh()
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(deletingWorkflowId = null, error = result.message) }
                }
            }
        }
    }

    fun runWorkflow(workflowId: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(runningWorkflowId = workflowId, error = null, successMessage = null) }
            when (val result = repository.executeWorkflow(workflowId)) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            runningWorkflowId = null,
                            successMessage = "Workflow ${result.data.status}",
                            selectedWorkflowId = workflowId
                        )
                    }
                    loadExecutions(workflowId)
                    refresh()
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(runningWorkflowId = null, error = result.message) }
                }
            }
        }
    }

    fun loadExecutions(workflowId: String) {
        viewModelScope.launch {
            _uiState.update { it.copy(selectedWorkflowId = workflowId, error = null) }
            when (val result = repository.getWorkflowExecutions(workflowId)) {
                is ApiResult.Success -> {
                    _uiState.update { it.copy(executions = result.data.executions) }
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message) }
                }
            }
        }
    }

    fun clearSelection() {
        _uiState.update { it.copy(selectedWorkflowId = null, executions = emptyList()) }
    }

    fun consumeBanner() {
        _uiState.update { it.copy(error = null, successMessage = null) }
    }
}
