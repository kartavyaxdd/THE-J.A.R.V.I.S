package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AccountBalanceWallet
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AssistChip
import androidx.compose.material3.AssistChipDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.jarvis.client.data.model.Budget
import com.jarvis.client.data.model.Expense
import com.jarvis.client.data.model.SpendingAlert
import com.jarvis.client.data.model.SpendingTrend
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
import com.jarvis.client.ui.viewmodel.FinanceViewModel
import kotlin.math.roundToInt

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FinanceScreen(
    viewModel: FinanceViewModel = hiltViewModel()
) {
    val uiState by viewModel.uiState.collectAsState()
    var showBudgetDialog by remember { mutableStateOf(false) }
    var budgetCategory by remember { mutableStateOf("") }
    var budgetAmount by remember { mutableStateOf("") }
    var budgetThreshold by remember { mutableStateOf("0.8") }

    Scaffold(
        containerColor = DeepBlack,
        topBar = {
            TopAppBar(
                title = { Text("Finance", color = TextPrimary) },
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
                    EmptyPanel("Syncing finance data...")
                }
            }

            item {
                FinanceOverview(
                    month = uiState.selectedMonth,
                    totalSpent = uiState.breakdown?.total ?: 0.0,
                    totalBudget = uiState.budgets.sumOf { it.amount },
                    expenseCount = uiState.expenses.size,
                    alertCount = uiState.alerts.size
                )
            }

            if (uiState.categories.isNotEmpty()) {
                item { SectionTitle("Categories") }
                item {
                    CategoryStrip(categories = uiState.categories)
                }
            }

            if (uiState.trends.isNotEmpty()) {
                item { SectionTitle("Trend") }
                item {
                    SpendingTrendStrip(trends = uiState.trends)
                }
            }

            if (uiState.alerts.isNotEmpty()) {
                item { SectionTitle("Budget Alerts") }
                items(uiState.alerts, key = { "${it.category}-${it.message}" }) { alert ->
                    FinanceAlertCard(alert)
                }
            }

            item { SectionTitle("Quick Add") }

            item {
                GlassCard {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        OutlinedTextField(
                            value = uiState.addExpenseInput,
                            onValueChange = viewModel::updateExpenseInput,
                            modifier = Modifier.fillMaxWidth(),
                            label = { Text("Add expense") },
                            placeholder = { Text("spent 50 on groceries yesterday") },
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = PrimaryPurple,
                                unfocusedBorderColor = GlassBorder
                            )
                        )
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Button(
                                onClick = viewModel::addExpense,
                                colors = ButtonDefaults.buttonColors(containerColor = PrimaryPurple)
                            ) {
                                Icon(Icons.Default.Add, contentDescription = null)
                                Spacer(modifier = Modifier.width(8.dp))
                                Text("Add")
                            }
                            TextButton(onClick = { showBudgetDialog = true }) {
                                Text("Set budget", color = CyanAccent)
                            }
                        }
                        MonthPicker(
                            month = uiState.selectedMonth,
                            onMonthChange = viewModel::updateMonth
                        )
                    }
                }
            }

            if (uiState.budgets.isNotEmpty()) {
                item { SectionTitle("Budgets") }
                items(uiState.budgets, key = { it.id }) { budget ->
                    val spent = uiState.breakdown?.budgetStatus?.get(budget.category)?.spent ?: 0.0
                    BudgetCard(budget = budget, spent = spent)
                }
            }

            item { SectionTitle("Recent Expenses") }

            if (uiState.expenses.isEmpty()) {
                item { EmptyPanel("No expenses recorded for ${uiState.selectedMonth}.") }
            } else {
                items(uiState.expenses.take(20), key = { it.id }) { expense ->
                    ExpenseCard(expense = expense, onDelete = { viewModel.deleteExpense(expense.id) })
                }
            }
        }
    }

    if (showBudgetDialog) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { showBudgetDialog = false },
            containerColor = SurfaceDark,
            title = { Text("Set budget", color = TextPrimary) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    OutlinedTextField(
                        value = budgetCategory,
                        onValueChange = { budgetCategory = it },
                        label = { Text("Category") },
                        modifier = Modifier.fillMaxWidth(),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = PrimaryPurple,
                            unfocusedBorderColor = GlassBorder
                        )
                    )
                    OutlinedTextField(
                        value = budgetAmount,
                        onValueChange = { budgetAmount = it.filter { ch -> ch.isDigit() || ch == '.' } },
                        label = { Text("Monthly amount") },
                        modifier = Modifier.fillMaxWidth(),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = PrimaryPurple,
                            unfocusedBorderColor = GlassBorder
                        )
                    )
                    OutlinedTextField(
                        value = budgetThreshold,
                        onValueChange = { budgetThreshold = it.filter { ch -> ch.isDigit() || ch == '.' } },
                        label = { Text("Alert threshold") },
                        modifier = Modifier.fillMaxWidth(),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = CyanAccent,
                            unfocusedBorderColor = GlassBorder
                        )
                    )
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        viewModel.setBudget(
                            category = budgetCategory,
                            amount = budgetAmount.toDoubleOrNull() ?: 0.0,
                            alertThreshold = budgetThreshold.toDoubleOrNull() ?: 0.8
                        )
                        showBudgetDialog = false
                        budgetCategory = ""
                        budgetAmount = ""
                        budgetThreshold = "0.8"
                    }
                ) {
                    Text("Save", color = PrimaryPurple)
                }
            },
            dismissButton = {
                TextButton(onClick = { showBudgetDialog = false }) {
                    Text("Cancel", color = TextSecondary)
                }
            }
        )
    }
}

@Composable
private fun FinanceOverview(
    month: String,
    totalSpent: Double,
    totalBudget: Double,
    expenseCount: Int,
    alertCount: Int
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        OverviewCard(
            modifier = Modifier.weight(1f),
            title = month,
            value = currency(totalSpent),
            hint = "$expenseCount expenses"
        )
        OverviewCard(
            modifier = Modifier.weight(1f),
            title = "Budget",
            value = currency(totalBudget),
            hint = if (totalBudget > 0.0) "${((totalSpent / totalBudget) * 100).roundToInt()}% used" else "No cap set"
        )
        OverviewCard(
            modifier = Modifier.weight(1f),
            title = "Alerts",
            value = alertCount.toString(),
            hint = if (alertCount > 0) "Needs attention" else "All clear"
        )
    }
}

@Composable
private fun OverviewCard(modifier: Modifier = Modifier, title: String, value: String, hint: String) {
    GlassCard(modifier = modifier) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text(text = title, style = MaterialTheme.typography.labelMedium, color = TextTertiary)
            Text(text = value, style = MaterialTheme.typography.headlineSmall, color = TextPrimary)
            Text(text = hint, style = MaterialTheme.typography.bodySmall, color = TextSecondary)
        }
    }
}

@Composable
private fun FinanceAlertCard(alert: SpendingAlert) {
    val color = if (alert.severity.equals("high", true)) ErrorRed else AmberWarning
    GlassCard(backgroundColor = color.copy(alpha = 0.12f)) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Icon(Icons.Default.Warning, contentDescription = null, tint = color)
            Column(modifier = Modifier.weight(1f)) {
                Text(text = alert.category, style = MaterialTheme.typography.bodyLarge, color = TextPrimary)
                Text(text = alert.message, style = MaterialTheme.typography.bodySmall, color = TextSecondary)
            }
            AssistChip(
                onClick = {},
                label = { Text("${alert.percentage.roundToInt()}%") },
                colors = AssistChipDefaults.assistChipColors(
                    containerColor = color.copy(alpha = 0.15f),
                    labelColor = color
                )
            )
        }
    }
}

@Composable
private fun CategoryStrip(categories: List<String>) {
    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items(categories.take(10), key = { it }) { category ->
            AssistChip(
                onClick = {},
                label = { Text(category) },
                colors = AssistChipDefaults.assistChipColors(
                    containerColor = categoryColor(category).copy(alpha = 0.14f),
                    labelColor = categoryColor(category)
                )
            )
        }
    }
}

@Composable
private fun SpendingTrendStrip(trends: List<SpendingTrend>) {
    LazyRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        items(items = trends.take(6), key = { it.month }) { trend ->
            GlassCard {
                Column(
                    modifier = Modifier.padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Text(
                        text = trend.month,
                        style = MaterialTheme.typography.labelMedium,
                        color = TextTertiary
                    )
                    Text(
                        text = currency(trend.total),
                        style = MaterialTheme.typography.titleMedium,
                        color = TextPrimary
                    )
                    Text(
                        text = "${trend.byCategory.size} categories",
                        style = MaterialTheme.typography.bodySmall,
                        color = TextSecondary
                    )
                }
            }
        }
    }
}

@Composable
private fun BudgetCard(budget: Budget, spent: Double) {
    val pct = if (budget.amount > 0.0) (spent / budget.amount).toFloat().coerceIn(0f, 1f) else 0f
    val color = when {
        pct >= 1f -> ErrorRed
        pct >= budget.alertThreshold.toFloat() -> AmberWarning
        else -> TealSuccess
    }
    GlassCard {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text(text = budget.category, style = MaterialTheme.typography.bodyLarge, color = TextPrimary)
                Text(text = "${(pct * 100).roundToInt()}%", style = MaterialTheme.typography.labelMedium, color = color)
            }
            LinearProgressIndicator(
                progress = pct,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(6.dp)
                    .clip(RoundedCornerShape(100.dp)),
                color = color,
                trackColor = GlassWhite
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text(text = currency(spent), style = MaterialTheme.typography.bodySmall, color = TextSecondary)
                Text(text = currency(budget.amount), style = MaterialTheme.typography.bodySmall, color = TextTertiary)
            }
        }
    }
}

@Composable
private fun ExpenseCard(expense: Expense, onDelete: () -> Unit) {
    GlassCard {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(16.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Surface(
                color = categoryColor(expense.category).copy(alpha = 0.18f),
                shape = CircleShape
            ) {
                Icon(
                    Icons.Default.AccountBalanceWallet,
                    contentDescription = null,
                    tint = categoryColor(expense.category),
                    modifier = Modifier.padding(10.dp)
                )
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(text = expense.description.ifBlank { expense.category }, style = MaterialTheme.typography.bodyLarge, color = TextPrimary)
                Text(text = "${expense.category} - ${expense.date}", style = MaterialTheme.typography.bodySmall, color = TextSecondary)
            }
            Text(text = currency(expense.amount), style = MaterialTheme.typography.bodyLarge, color = TextPrimary)
            IconButton(onClick = onDelete) {
                Icon(Icons.Default.Delete, contentDescription = "Delete", tint = TextTertiary)
            }
        }
    }
}

@Composable
private fun MonthPicker(month: String, onMonthChange: (String) -> Unit) {
    val chips = remember {
        generateSequence(java.time.LocalDate.now().withDayOfMonth(1)) { it.minusMonths(1) }
            .take(4)
            .map { it.toString().substring(0, 7) }
            .toList()
    }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        chips.forEach { candidate ->
            AssistChip(
                onClick = { onMonthChange(candidate) },
                label = { Text(candidate.substring(5)) },
                colors = AssistChipDefaults.assistChipColors(
                    containerColor = if (candidate == month) PrimaryPurple.copy(alpha = 0.18f) else GlassWhite,
                    labelColor = if (candidate == month) PrimaryPurple else TextSecondary
                )
            )
        }
    }
}

private fun currency(value: Double): String = "$" + String.format("%.2f", value)

private fun categoryColor(category: String): Color = when (category.lowercase()) {
    "groceries" -> TealSuccess
    "dining" -> AmberWarning
    "transportation" -> CyanAccent
    "shopping" -> PrimaryPurple
    "healthcare" -> ErrorRed
    else -> TextSecondary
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
