package com.jarvis.client.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Route
import androidx.compose.material.icons.filled.Schedule
import androidx.compose.material3.AssistChip
import androidx.compose.material3.AssistChipDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.jarvis.client.data.model.WorkflowExecutionSummary
import com.jarvis.client.data.model.WorkflowSummary
import com.jarvis.client.ui.components.GlassCard
import com.jarvis.client.ui.components.StatusBanner
import com.jarvis.client.ui.theme.AmberWarning
import com.jarvis.client.ui.theme.CyanAccent
import com.jarvis.client.ui.theme.DeepBlack
import com.jarvis.client.ui.theme.ErrorRed
import com.jarvis.client.ui.theme.GlassBorder
import com.jarvis.client.ui.theme.GlassWhite
import com.jarvis.client.ui.theme.PrimaryPurple
import com.jarvis.client.ui.theme.SurfaceDark
import com.jarvis.client.ui.theme.TealSuccess
import com.jarvis.client.ui.theme.TextPrimary
import com.jarvis.client.ui.theme.TextSecondary
import com.jarvis.client.ui.theme.TextTertiary
import com.jarvis.client.ui.viewmodel.WorkflowsViewModel

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WorkflowsScreen(
    viewModel: WorkflowsViewModel = hiltViewModel()
) {
    val uiState by viewModel.uiState.collectAsState()
    var showCreateDialog by remember { mutableStateOf(false) }
    var showEditorDialog by remember { mutableStateOf(false) }
    var editingWorkflowId by remember { mutableStateOf<String?>(null) }
    var workflowName by remember { mutableStateOf("") }
    var workflowDescription by remember { mutableStateOf("") }
    var workflowTags by remember { mutableStateOf("") }
    var workflowEnabled by remember { mutableStateOf(true) }
    var naturalLanguage by remember { mutableStateOf("") }
    var pendingNlCreate by remember { mutableStateOf(false) }
    var pendingEditorSave by remember { mutableStateOf(false) }

    fun openEditor(workflow: WorkflowSummary?) {
        editingWorkflowId = workflow?.id
        workflowName = workflow?.name.orEmpty()
        workflowDescription = workflow?.description.orEmpty()
        workflowTags = workflow?.tags?.joinToString(", ").orEmpty()
        workflowEnabled = workflow?.enabled ?: true
        showEditorDialog = true
    }

    LaunchedEffect(uiState.creatingFromNl, uiState.successMessage, uiState.error, pendingNlCreate) {
        if (!pendingNlCreate || uiState.creatingFromNl) {
            return@LaunchedEffect
        }
        if (!uiState.error.isNullOrBlank()) {
            pendingNlCreate = false
            return@LaunchedEffect
        }
        if (!uiState.successMessage.isNullOrBlank()) {
            showCreateDialog = false
            naturalLanguage = ""
            pendingNlCreate = false
        }
    }

    LaunchedEffect(uiState.savingWorkflowId, uiState.successMessage, uiState.error, pendingEditorSave) {
        if (!pendingEditorSave || uiState.savingWorkflowId != null) {
            return@LaunchedEffect
        }
        if (!uiState.error.isNullOrBlank()) {
            pendingEditorSave = false
            return@LaunchedEffect
        }
        if (!uiState.successMessage.isNullOrBlank()) {
            showEditorDialog = false
            editingWorkflowId = null
            workflowName = ""
            workflowDescription = ""
            workflowTags = ""
            workflowEnabled = true
            pendingEditorSave = false
        }
    }

    Scaffold(
        containerColor = DeepBlack,
        topBar = {
            TopAppBar(
                title = { Text("Workflows", color = TextPrimary) },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = SurfaceDark),
                actions = {
                    IconButton(onClick = viewModel::refresh) {
                        Icon(Icons.Default.Refresh, contentDescription = "Refresh", tint = TextSecondary)
                    }
                }
            )
        }
    ) { paddingValues ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            item {
                StatusBanner(
                    error = uiState.error,
                    success = uiState.successMessage,
                    onDismiss = viewModel::consumeBanner
                )
            }

            if (uiState.isLoading) {
                item {
                    EmptyPanel("Syncing workflows...")
                }
            }

            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    SummaryMetric(
                        modifier = Modifier.weight(1f),
                        title = "Total",
                        value = uiState.workflows.size.toString(),
                        hint = "Saved"
                    )
                    SummaryMetric(
                        modifier = Modifier.weight(1f),
                        title = "Runs",
                        value = uiState.workflows.sumOf { it.executionCount }.toString(),
                        hint = "Lifetime"
                    )
                    SummaryMetric(
                        modifier = Modifier.weight(1f),
                        title = "Health",
                        value = "${workflowHealth(uiState.workflows)}%",
                        hint = "Success rate"
                    )
                }
            }

            item {
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Button(
                        onClick = { showCreateDialog = true },
                        colors = ButtonDefaults.buttonColors(containerColor = PrimaryPurple)
                    ) {
                        Icon(Icons.Default.AutoAwesome, contentDescription = null)
                        Spacer(modifier = Modifier.width(8.dp))
                        Text("Generate")
                    }
                    TextButton(onClick = { openEditor(null) }) {
                        Text("New", color = CyanAccent)
                    }
                    TextButton(onClick = viewModel::clearSelection) {
                        Text("Clear details", color = CyanAccent)
                    }
                }
            }

            if (uiState.workflows.isEmpty()) {
                item {
                    EmptyPanel("No workflows available. Generate one from natural language to start.")
                }
            } else {
                items(uiState.workflows, key = { it.id }) { workflow ->
                    WorkflowCard(
                        workflow = workflow,
                        running = uiState.runningWorkflowId == workflow.id,
                        selected = uiState.selectedWorkflowId == workflow.id,
                        saving = uiState.savingWorkflowId == workflow.id,
                        deleting = uiState.deletingWorkflowId == workflow.id,
                        onRun = { viewModel.runWorkflow(workflow.id) },
                        onInspect = { viewModel.loadExecutions(workflow.id) },
                        onToggleEnabled = { viewModel.toggleWorkflowEnabled(workflow) },
                        onEdit = { openEditor(workflow) },
                        onDelete = { viewModel.deleteWorkflow(workflow.id) }
                    )
                }
            }

            if (uiState.selectedWorkflowId != null) {
                item { SectionTitle("Recent Executions") }
                if (uiState.executions.isEmpty()) {
                    item { EmptyPanel("No executions recorded for this workflow yet.") }
                } else {
                    items(uiState.executions, key = { it.id }) { execution ->
                        ExecutionCard(execution)
                    }
                }
            }
        }
    }

    if (showCreateDialog) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { showCreateDialog = false },
            containerColor = SurfaceDark,
            title = { Text("Create workflow", color = TextPrimary) },
            text = {
                OutlinedTextField(
                    value = naturalLanguage,
                    onValueChange = { naturalLanguage = it },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("Describe the workflow") },
                    placeholder = { Text("Every morning summarize important email and notify me.") },
                    minLines = 4,
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = PrimaryPurple,
                        unfocusedBorderColor = GlassBorder
                    )
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        pendingNlCreate = true
                        viewModel.createFromNaturalLanguage(naturalLanguage)
                    },
                    enabled = naturalLanguage.length >= 10 && !uiState.creatingFromNl
                ) {
                    Text(if (uiState.creatingFromNl) "Creating..." else "Create", color = PrimaryPurple)
                }
            },
            dismissButton = {
                TextButton(onClick = { showCreateDialog = false }) {
                    Text("Cancel", color = TextSecondary)
                }
            }
        )
    }

    if (showEditorDialog) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { showEditorDialog = false },
            containerColor = SurfaceDark,
            title = { Text(if (editingWorkflowId == null) "New workflow" else "Edit workflow", color = TextPrimary) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedTextField(
                        value = workflowName,
                        onValueChange = { workflowName = it },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("Name") },
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = PrimaryPurple,
                            unfocusedBorderColor = GlassBorder
                        )
                    )
                    OutlinedTextField(
                        value = workflowDescription,
                        onValueChange = { workflowDescription = it },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("Description") },
                        minLines = 3,
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = PrimaryPurple,
                            unfocusedBorderColor = GlassBorder
                        )
                    )
                    OutlinedTextField(
                        value = workflowTags,
                        onValueChange = { workflowTags = it },
                        modifier = Modifier.fillMaxWidth(),
                        label = { Text("Tags") },
                        placeholder = { Text("daily, email, summary") },
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = CyanAccent,
                            unfocusedBorderColor = GlassBorder
                        )
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("Enabled", color = TextPrimary)
                        Switch(checked = workflowEnabled, onCheckedChange = { workflowEnabled = it })
                    }
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        pendingEditorSave = true
                        viewModel.saveWorkflow(
                            workflowId = editingWorkflowId,
                            name = workflowName,
                            description = workflowDescription,
                            enabled = workflowEnabled,
                            tagsInput = workflowTags
                        )
                    },
                    enabled = workflowName.isNotBlank() && uiState.savingWorkflowId == null
                ) {
                    Text(
                        if (uiState.savingWorkflowId != null) "Saving..." else "Save",
                        color = PrimaryPurple
                    )
                }
            },
            dismissButton = {
                TextButton(onClick = { showEditorDialog = false }) {
                    Text("Cancel", color = TextSecondary)
                }
            }
        )
    }
}

@Composable
private fun SummaryMetric(modifier: Modifier = Modifier, title: String, value: String, hint: String) {
    GlassCard(modifier = modifier) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text(title, style = MaterialTheme.typography.labelMedium, color = TextTertiary)
            Text(value, style = MaterialTheme.typography.headlineSmall, color = TextPrimary)
            Text(hint, style = MaterialTheme.typography.bodySmall, color = TextSecondary)
        }
    }
}

@Composable
private fun WorkflowCard(
    workflow: WorkflowSummary,
    running: Boolean,
    selected: Boolean,
    saving: Boolean,
    deleting: Boolean,
    onRun: () -> Unit,
    onInspect: () -> Unit,
    onToggleEnabled: () -> Unit,
    onEdit: () -> Unit,
    onDelete: () -> Unit
) {
    GlassCard(backgroundColor = if (selected) PrimaryPurple.copy(alpha = 0.12f) else GlassWhite) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(workflow.name, style = MaterialTheme.typography.titleMedium, color = TextPrimary)
                    if (!workflow.description.isNullOrBlank()) {
                        Text(workflow.description, style = MaterialTheme.typography.bodySmall, color = TextSecondary)
                    }
                }
                AssistChip(
                    onClick = onToggleEnabled,
                    label = { Text(if (saving) "Saving" else if (workflow.enabled) "Enabled" else "Paused") },
                    colors = AssistChipDefaults.assistChipColors(
                        containerColor = if (workflow.enabled) TealSuccess.copy(alpha = 0.15f) else AmberWarning.copy(alpha = 0.15f),
                        labelColor = if (workflow.enabled) TealSuccess else AmberWarning
                    )
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                AssistChip(
                    onClick = onInspect,
                    label = { Text("${workflow.steps.size} steps") },
                    leadingIcon = { Icon(Icons.Default.Route, contentDescription = null) },
                    colors = AssistChipDefaults.assistChipColors(containerColor = GlassWhite, labelColor = TextPrimary)
                )
                AssistChip(
                    onClick = onInspect,
                    label = { Text("${workflow.executionCount} runs") },
                    leadingIcon = { Icon(Icons.Default.Schedule, contentDescription = null) },
                    colors = AssistChipDefaults.assistChipColors(containerColor = GlassWhite, labelColor = TextPrimary)
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Button(
                    onClick = onRun,
                    enabled = workflow.enabled && !running && !saving && !deleting,
                    colors = ButtonDefaults.buttonColors(containerColor = PrimaryPurple)
                ) {
                    Icon(Icons.Default.PlayArrow, contentDescription = null)
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(if (running) "Running" else "Run")
                }
                TextButton(onClick = onInspect) {
                    Text(if (selected) "Refresh" else "Inspect", color = CyanAccent)
                }
                TextButton(onClick = onEdit, enabled = !saving && !deleting) {
                    Text("Edit", color = CyanAccent)
                }
                TextButton(onClick = onDelete, enabled = !saving && !deleting) {
                    Text(if (deleting) "Deleting..." else "Delete", color = ErrorRed)
                }
            }
            AnimatedVisibility(visible = selected) {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    workflow.steps.take(4).forEachIndexed { index, step ->
                        Surface(
                            color = GlassWhite,
                            shape = RoundedCornerShape(14.dp)
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(12.dp),
                                horizontalArrangement = Arrangement.spacedBy(12.dp)
                            ) {
                                Text("${index + 1}", style = MaterialTheme.typography.labelMedium, color = PrimaryPurple)
                                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                    Text(
                                        step.name ?: step.id,
                                        style = MaterialTheme.typography.bodyMedium,
                                        color = TextPrimary
                                    )
                                    Text(
                                        step.action.type.ifBlank { "action" },
                                        style = MaterialTheme.typography.bodySmall,
                                        color = TextSecondary
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ExecutionCard(execution: WorkflowExecutionSummary) {
    val color = when (execution.status.lowercase()) {
        "completed" -> TealSuccess
        "failed" -> ErrorRed
        "running" -> CyanAccent
        else -> AmberWarning
    }
    GlassCard {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.Top
        ) {
            Icon(Icons.Default.Route, contentDescription = null, tint = color)
            Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                    text = execution.status.replaceFirstChar { it.uppercase() },
                    style = MaterialTheme.typography.bodyLarge,
                    color = TextPrimary
                )
                Text(
                    text = "${execution.stepsExecuted}/${execution.stepsTotal} steps",
                    style = MaterialTheme.typography.bodySmall,
                    color = TextSecondary
                )
                if (!execution.errorMessage.isNullOrBlank()) {
                    Text(execution.errorMessage, style = MaterialTheme.typography.bodySmall, color = ErrorRed)
                }
            }
            Text(
                text = execution.startedAt?.take(16) ?: "--",
                style = MaterialTheme.typography.labelSmall,
                color = TextTertiary
            )
        }
    }
}

private fun workflowHealth(workflows: List<WorkflowSummary>): Int {
    val runs = workflows.sumOf { it.executionCount }
    if (runs == 0) return 100
    val failures = workflows.sumOf { it.errorCount }
    return (((runs - failures).toFloat() / runs.toFloat()) * 100f).toInt().coerceIn(0, 100)
}

@Composable
private fun SectionTitle(text: String) {
    Text(text = text, style = MaterialTheme.typography.titleMedium, color = TextPrimary)
}

@Composable
private fun EmptyPanel(message: String) {
    GlassCard {
        Text(
            text = message,
            modifier = Modifier.padding(16.dp),
            style = MaterialTheme.typography.bodyMedium,
            color = TextSecondary
        )
    }
}
