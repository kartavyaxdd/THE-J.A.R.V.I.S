package com.jarvis.client.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class Expense(
    val id: String,
    val amount: Double,
    val category: String,
    val description: String,
    val date: String,
    val source: String? = null
)

@Serializable
data class AddExpenseRequest(
    val text: String? = null,
    val amount: Double? = null,
    val category: String? = null,
    val description: String? = null,
    val date: String? = null
)

@Serializable
data class Budget(
    val id: String,
    val category: String,
    val amount: Double,
    val month: String,
    @SerialName("alert_threshold") val alertThreshold: Double
)

@Serializable
data class SetBudgetRequest(
    val category: String,
    val amount: Double,
    val month: String,
    @SerialName("alert_threshold") val alertThreshold: Double = 0.8
)

@Serializable
data class MonthlyBreakdown(
    val month: String,
    val total: Double,
    @SerialName("by_category") val byCategory: Map<String, Double>,
    @SerialName("budget_status") val budgetStatus: Map<String, BudgetStatus>
)

@Serializable
data class BudgetStatus(
    val budget: Double,
    val spent: Double,
    val remaining: Double,
    val percentage: Double,
    val alert: Boolean
)

@Serializable
data class SpendingAlert(
    val category: String,
    val message: String,
    val severity: String,
    val percentage: Double
)

@Serializable
data class SpendingTrend(
    val month: String,
    val total: Double,
    @SerialName("by_category") val byCategory: Map<String, Double>
)
