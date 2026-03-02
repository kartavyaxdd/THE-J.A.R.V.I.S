"""
Finance Connector
================
Connector for personal finance management.
Provides actions for expense tracking, budget management, and spending analysis.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.connectors.base import (
    BaseConnector,
    ConnectorAction,
    ConnectorConfig,
    RequestMethod,
    ConnectorResponse,
)

logger = logging.getLogger("J.A.R.V.I.S")


class FinanceConnector(BaseConnector):
    """
    Finance tracker connector for personal expense and budget management.
    """

    def __init__(self, config: ConnectorConfig, finance_service=None):
        super().__init__("finance", config)
        self._finance_service = finance_service

    def set_finance_service(self, finance_service):
        """Set the finance service after initialization."""
        self._finance_service = finance_service

    def _register_actions(self):
        self.register_action(
            ConnectorAction(
                name="add_expense",
                description="Add a new expense using natural language like 'spent $50 on groceries yesterday'",
                method=RequestMethod.POST,
                endpoint="/finance/expenses",
                parameters=[],
                returns="Expense details including ID, amount, category, and date",
            )
        )
        self.register_action(
            ConnectorAction(
                name="list_expenses",
                description="List all expenses, optionally filtered by month and category",
                method=RequestMethod.GET,
                endpoint="/finance/expenses",
                parameters=[
                    {"name": "month", "type": "string", "description": "Month in YYYY-MM format", "required": False},
                    {"name": "category", "type": "string", "description": "Filter by category", "required": False},
                ],
                returns="List of expenses",
            )
        )
        self.register_action(
            ConnectorAction(
                name="set_budget",
                description="Set a monthly budget for a category",
                method=RequestMethod.POST,
                endpoint="/finance/budgets",
                parameters=[
                    {"name": "category", "type": "string", "description": "Budget category", "required": True},
                    {"name": "amount", "type": "number", "description": "Budget amount", "required": True},
                    {"name": "month", "type": "string", "description": "Month in YYYY-MM format", "required": True},
                    {"name": "alert_threshold", "type": "number", "description": "Alert when percent reached (0-1)", "default": 0.8},
                ],
                returns="Budget details",
            )
        )
        self.register_action(
            ConnectorAction(
                name="get_budgets",
                description="Get all budgets for a month",
                method=RequestMethod.GET,
                endpoint="/finance/budgets",
                parameters=[
                    {"name": "month", "type": "string", "description": "Month in YYYY-MM format", "required": False},
                ],
                returns="List of budgets with spending status",
            )
        )
        self.register_action(
            ConnectorAction(
                name="get_monthly_breakdown",
                description="Get detailed spending breakdown for a month",
                method=RequestMethod.GET,
                endpoint="/finance/breakdown",
                parameters=[
                    {"name": "month", "type": "string", "description": "Month in YYYY-MM format", "required": True},
                ],
                returns="Monthly breakdown with totals and budget status",
            )
        )
        self.register_action(
            ConnectorAction(
                name="get_spending_alerts",
                description="Get spending alerts when approaching budget limits",
                method=RequestMethod.GET,
                endpoint="/finance/alerts",
                parameters=[
                    {"name": "month", "type": "string", "description": "Month in YYYY-MM format", "required": False},
                ],
                returns="List of budget alerts",
            )
        )
        self.register_action(
            ConnectorAction(
                name="get_spending_trends",
                description="Get spending trends over multiple months",
                method=RequestMethod.GET,
                endpoint="/finance/trends",
                parameters=[
                    {"name": "months", "type": "integer", "description": "Number of months to look back", "default": 6},
                ],
                returns="List of monthly totals and category breakdowns",
            )
        )

    def execute_action(self, action_name: str, **params) -> ConnectorResponse:
        """Execute finance actions."""
        if not self._finance_service:
            return ConnectorResponse(
                success=False,
                status_code=503,
                error="Finance service not initialized",
            )

        try:
            if action_name in ("add_expense", "finance_add_expense"):
                text = params.get("text", "")
                expense = self._finance_service.parse_and_add_expense(text)
                if expense:
                    return ConnectorResponse(
                        success=True,
                        status_code=201,
                        data={
                            "id": expense.id,
                            "amount": expense.amount,
                            "category": expense.category,
                            "description": expense.description,
                            "date": expense.date,
                        },
                    )
                return ConnectorResponse(
                    success=False,
                    status_code=400,
                    error="Could not parse expense input",
                )

            elif action_name in ("list_expenses", "finance_list_expenses"):
                month = params.get("month")
                category = params.get("category")
                expenses = self._finance_service.get_expenses(month=month, category=category)
                return ConnectorResponse(
                    success=True,
                    status_code=200,
                    data=[
                        {
                            "id": e.id,
                            "amount": e.amount,
                            "category": e.category,
                            "description": e.description,
                            "date": e.date,
                        }
                        for e in expenses
                    ],
                )

            elif action_name in ("set_budget", "finance_set_budget"):
                category = params.get("category")
                amount = float(params.get("amount", 0))
                month = params.get("month")
                alert_threshold = float(params.get("alert_threshold", 0.8))
                budget = self._finance_service.set_budget(category, amount, month, alert_threshold)
                return ConnectorResponse(
                    success=True,
                    status_code=201,
                    data=asdict(budget),
                )

            elif action_name in ("get_budgets", "finance_get_budgets"):
                month = params.get("month")
                budgets = self._finance_service.get_budgets(month=month)
                return ConnectorResponse(
                    success=True,
                    status_code=200,
                    data=[asdict(b) for b in budgets],
                )

            elif action_name in ("get_monthly_breakdown", "finance_get_monthly_breakdown"):
                month = params.get("month")
                breakdown = self._finance_service.get_monthly_breakdown(month)
                return ConnectorResponse(
                    success=True,
                    status_code=200,
                    data={
                        "month": breakdown.month,
                        "total": breakdown.total,
                        "by_category": breakdown.by_category,
                        "budget_status": breakdown.budget_status,
                    },
                )

            elif action_name in ("get_spending_alerts", "finance_get_spending_alerts"):
                month = params.get("month")
                if not month:
                    month = datetime.now(timezone.utc).strftime("%Y-%m")
                alerts = self._finance_service.get_spending_alerts(month)
                return ConnectorResponse(
                    success=True,
                    status_code=200,
                    data=alerts,
                )

            elif action_name in ("get_spending_trends", "finance_get_spending_trends"):
                months = int(params.get("months", 6))
                trends = self._finance_service.get_spending_trends(months)
                return ConnectorResponse(
                    success=True,
                    status_code=200,
                    data=trends,
                )

            return ConnectorResponse(
                success=False,
                status_code=404,
                error=f"Unknown action: {action_name}",
            )

        except Exception as e:
            logger.error(f"Finance action error: {e}")
            return ConnectorResponse(
                success=False,
                status_code=500,
                error=str(e),
            )


def asdict(obj):
    """Simple asdict for Budget dataclass."""
    if hasattr(obj, "__dataclass_fields__"):
        return {f: getattr(obj, f) for f in obj.__dataclass_fields__}
    return obj
