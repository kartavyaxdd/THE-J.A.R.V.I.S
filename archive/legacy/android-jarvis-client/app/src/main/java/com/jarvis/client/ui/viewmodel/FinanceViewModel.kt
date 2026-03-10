package com.jarvis.client.ui.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.jarvis.client.data.model.Budget
import com.jarvis.client.data.model.Expense
import com.jarvis.client.data.model.MonthlyBreakdown
import com.jarvis.client.data.model.SpendingAlert
import com.jarvis.client.data.model.SpendingTrend
import com.jarvis.client.data.repository.ApiResult
import com.jarvis.client.data.repository.JarvisRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.async
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.supervisorScope
import java.time.LocalDate
import javax.inject.Inject

data class FinanceUiState(
    val selectedMonth: String = LocalDate.now().toString().substring(0, 7),
    val isLoading: Boolean = false,
    val expenses: List<Expense> = emptyList(),
    val budgets: List<Budget> = emptyList(),
    val breakdown: MonthlyBreakdown? = null,
    val alerts: List<SpendingAlert> = emptyList(),
    val trends: List<SpendingTrend> = emptyList(),
    val categories: List<String> = emptyList(),
    val addExpenseInput: String = "",
    val error: String? = null,
    val successMessage: String? = null
)

@HiltViewModel
class FinanceViewModel @Inject constructor(
    private val repository: JarvisRepository
) : ViewModel() {

    private val _uiState = MutableStateFlow(FinanceUiState())
    val uiState: StateFlow<FinanceUiState> = _uiState.asStateFlow()

    init {
        refresh()
    }

    fun refresh() {
        viewModelScope.launch {
            _uiState.update { it.copy(isLoading = true, error = null) }
            val month = _uiState.value.selectedMonth
            supervisorScope {
                val expenses = async { repository.getExpenses(month = month) }
                val budgets = async { repository.getBudgets(month = month) }
                val breakdown = async { repository.getBreakdown(month) }
                val alerts = async { repository.getAlerts(month) }
                val trends = async { repository.getTrends(6) }
                val categories = async { repository.getCategories() }

                applyResult(expenses.await()) { state, data -> state.copy(expenses = data) }
                applyResult(budgets.await()) { state, data -> state.copy(budgets = data) }
                applyResult(breakdown.await()) { state, data -> state.copy(breakdown = data) }
                applyResult(alerts.await()) { state, data -> state.copy(alerts = data) }
                applyResult(trends.await()) { state, data -> state.copy(trends = data) }
                applyResult(categories.await()) { state, data -> state.copy(categories = data) }
            }
            _uiState.update { it.copy(isLoading = false) }
        }
    }

    fun updateMonth(month: String) {
        _uiState.update { it.copy(selectedMonth = month) }
        refresh()
    }

    fun updateExpenseInput(value: String) {
        _uiState.update { it.copy(addExpenseInput = value) }
    }

    fun addExpense() {
        val text = _uiState.value.addExpenseInput.trim()
        if (text.isBlank()) return
        viewModelScope.launch {
            when (val result = repository.addExpense(text = text)) {
                is ApiResult.Success -> {
                    _uiState.update {
                        it.copy(
                            addExpenseInput = "",
                            successMessage = "Expense added",
                            error = null
                        )
                    }
                    refresh()
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message, successMessage = null) }
                }
            }
        }
    }

    fun deleteExpense(id: String) {
        viewModelScope.launch {
            when (val result = repository.deleteExpense(id)) {
                is ApiResult.Success -> {
                    _uiState.update { it.copy(successMessage = "Expense removed", error = null) }
                    refresh()
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message, successMessage = null) }
                }
            }
        }
    }

    fun setBudget(category: String, amount: Double, alertThreshold: Double) {
        if (category.isBlank() || amount <= 0) return
        viewModelScope.launch {
            when (
                val result = repository.setBudget(
                    category = category,
                    amount = amount,
                    month = _uiState.value.selectedMonth,
                    threshold = alertThreshold
                )
            ) {
                is ApiResult.Success -> {
                    _uiState.update { it.copy(successMessage = "Budget saved", error = null) }
                    refresh()
                }
                is ApiResult.Error -> {
                    _uiState.update { it.copy(error = result.message, successMessage = null) }
                }
            }
        }
    }

    fun consumeBanner() {
        _uiState.update { it.copy(error = null, successMessage = null) }
    }

    private fun <T> applyResult(
        result: ApiResult<T>,
        transform: (FinanceUiState, T) -> FinanceUiState
    ) {
        when (result) {
            is ApiResult.Success -> _uiState.update { transform(it, result.data) }
            is ApiResult.Error -> _uiState.update { current ->
                current.copy(error = current.error ?: result.message)
            }
        }
    }
}
