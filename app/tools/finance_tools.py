"""
Finance Tools
=============
Tools for personal finance management that can be exposed to Jarvis.
"""

import logging
from typing import Any, Dict, List

from app.tools.base import Tool, ToolCategory, ToolParameter, ToolSchema
from app.services.finance_service import FinanceTrackerService

logger = logging.getLogger("J.A.R.V.I.S")


class AddExpenseTool(Tool):
    """Add a new expense using natural language."""

    def __init__(self, finance_service: FinanceTrackerService):
        schema = ToolSchema(
            name="finance_add_expense",
            description="Add a new expense. Supports natural language like 'spent $50 on groceries yesterday' or 'bought lunch for $15'",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter(
                    "text",
                    str,
                    "Expense description in natural language (e.g., 'spent $50 on groceries yesterday')",
                    required=True,
                ),
            ],
            returns="Expense details including amount, category, and date",
        )
        super().__init__(schema)
        self._finance_service = finance_service

    def execute(self, text: str) -> Dict[str, Any]:
        try:
            expense = self._finance_service.parse_and_add_expense(text)
            if expense:
                return {
                    "status": "ok",
                    "expense": {
                        "id": expense.id,
                        "amount": expense.amount,
                        "category": expense.category,
                        "description": expense.description,
                        "date": expense.date,
                    },
                }
            return {"status": "error", "error": "Could not parse expense input"}
        except Exception as e:
            logger.error(f"AddExpenseTool failed: {e}")
            return {"status": "error", "error": str(e)}


class ListExpensesTool(Tool):
    """List expenses with optional filters."""

    def __init__(self, finance_service: FinanceTrackerService):
        schema = ToolSchema(
            name="finance_list_expenses",
            description="List expenses, optionally filtered by month and category",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("month", str, "Month in YYYY-MM format", required=False),
                ToolParameter("category", str, "Category to filter by", required=False),
            ],
            returns="List of expenses",
        )
        super().__init__(schema)
        self._finance_service = finance_service

    def execute(self, month: str = None, category: str = None) -> Dict[str, Any]:
        try:
            expenses = self._finance_service.get_expenses(month=month, category=category)
            return {
                "status": "ok",
                "expenses": [
                    {
                        "id": e.id,
                        "amount": e.amount,
                        "category": e.category,
                        "description": e.description,
                        "date": e.date,
                    }
                    for e in expenses
                ],
            }
        except Exception as e:
            logger.error(f"ListExpensesTool failed: {e}")
            return {"status": "error", "error": str(e)}


class SetBudgetTool(Tool):
    """Set a monthly budget for a category."""

    def __init__(self, finance_service: FinanceTrackerService):
        schema = ToolSchema(
            name="finance_set_budget",
            description="Set a monthly budget for a specific category",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("category", str, "Budget category (e.g., Groceries, Dining)", required=True),
                ToolParameter("amount", float, "Budget amount in dollars", required=True),
                ToolParameter("month", str, "Month in YYYY-MM format", required=True),
                ToolParameter("alert_threshold", float, "Alert when percent of budget reached (0-1)", required=False),
            ],
            returns="Budget details",
        )
        super().__init__(schema)
        self._finance_service = finance_service

    def execute(self, category: str, amount: float, month: str, alert_threshold: float = 0.8) -> Dict[str, Any]:
        try:
            budget = self._finance_service.set_budget(category, amount, month, alert_threshold)
            return {
                "status": "ok",
                "budget": {
                    "id": budget.id,
                    "category": budget.category,
                    "amount": budget.amount,
                    "month": budget.month,
                    "alert_threshold": budget.alert_threshold,
                },
            }
        except Exception as e:
            logger.error(f"SetBudgetTool failed: {e}")
            return {"status": "error", "error": str(e)}


class GetBudgetsTool(Tool):
    """Get budgets for a month."""

    def __init__(self, finance_service: FinanceTrackerService):
        schema = ToolSchema(
            name="finance_get_budgets",
            description="Get all budgets for a specific month",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("month", str, "Month in YYYY-MM format", required=False),
            ],
            returns="List of budgets with spending status",
        )
        super().__init__(schema)
        self._finance_service = finance_service

    def execute(self, month: str = None) -> Dict[str, Any]:
        try:
            budgets = self._finance_service.get_budgets(month=month)
            return {
                "status": "ok",
                "budgets": [
                    {
                        "id": b.id,
                        "category": b.category,
                        "amount": b.amount,
                        "month": b.month,
                        "alert_threshold": b.alert_threshold,
                    }
                    for b in budgets
                ],
            }
        except Exception as e:
            logger.error(f"GetBudgetsTool failed: {e}")
            return {"status": "error", "error": str(e)}


class GetMonthlyBreakdownTool(Tool):
    """Get monthly spending breakdown."""

    def __init__(self, finance_service: FinanceTrackerService):
        schema = ToolSchema(
            name="finance_monthly_breakdown",
            description="Get detailed spending breakdown for a specific month including totals and budget status",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("month", str, "Month in YYYY-MM format", required=True),
            ],
            returns="Monthly breakdown with totals, category breakdown, and budget status",
        )
        super().__init__(schema)
        self._finance_service = finance_service

    def execute(self, month: str) -> Dict[str, Any]:
        try:
            breakdown = self._finance_service.get_monthly_breakdown(month)
            return {
                "status": "ok",
                "breakdown": {
                    "month": breakdown.month,
                    "total": breakdown.total,
                    "by_category": breakdown.by_category,
                    "budget_status": breakdown.budget_status,
                },
            }
        except Exception as e:
            logger.error(f"GetMonthlyBreakdownTool failed: {e}")
            return {"status": "error", "error": str(e)}


class GetSpendingAlertsTool(Tool):
    """Get spending alerts for budget warnings."""

    def __init__(self, finance_service: FinanceTrackerService):
        schema = ToolSchema(
            name="finance_spending_alerts",
            description="Get spending alerts when approaching or exceeding budget limits",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("month", str, "Month in YYYY-MM format", required=False),
            ],
            returns="List of budget alerts",
        )
        super().__init__(schema)
        self._finance_service = finance_service

    def execute(self, month: str = None) -> Dict[str, Any]:
        try:
            from datetime import datetime, timezone
            if not month:
                month = datetime.now(timezone.utc).strftime("%Y-%m")
            alerts = self._finance_service.get_spending_alerts(month)
            return {"status": "ok", "alerts": alerts}
        except Exception as e:
            logger.error(f"GetSpendingAlertsTool failed: {e}")
            return {"status": "error", "error": str(e)}


class GetSpendingTrendsTool(Tool):
    """Get spending trends over time."""

    def __init__(self, finance_service: FinanceTrackerService):
        schema = ToolSchema(
            name="finance_spending_trends",
            description="Get spending trends over multiple months",
            category=ToolCategory.DATA,
            parameters=[
                ToolParameter("months", int, "Number of months to look back", required=False),
            ],
            returns="List of monthly totals and category breakdowns",
        )
        super().__init__(schema)
        self._finance_service = finance_service

    def execute(self, months: int = 6) -> Dict[str, Any]:
        try:
            trends = self._finance_service.get_spending_trends(months)
            return {"status": "ok", "trends": trends}
        except Exception as e:
            logger.error(f"GetSpendingTrendsTool failed: {e}")
            return {"status": "error", "error": str(e)}


def create_finance_tools(finance_service: FinanceTrackerService) -> List[Tool]:
    """Create all finance tools."""
    return [
        AddExpenseTool(finance_service),
        ListExpensesTool(finance_service),
        SetBudgetTool(finance_service),
        GetBudgetsTool(finance_service),
        GetMonthlyBreakdownTool(finance_service),
        GetSpendingAlertsTool(finance_service),
        GetSpendingTrendsTool(finance_service),
    ]
