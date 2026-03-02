import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict
from config import BASE_DIR

logger = logging.getLogger("J.A.R.V.I.S")

FINANCE_DATA_DIR = BASE_DIR / "database" / "finance"
EXPENSES_FILE = FINANCE_DATA_DIR / "expenses.json"
BUDGETS_FILE = FINANCE_DATA_DIR / "budgets.json"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


DEFAULT_CATEGORIES = [
    "Groceries",
    "Dining",
    "Transportation",
    "Utilities",
    "Entertainment",
    "Shopping",
    "Healthcare",
    "Housing",
    "Subscriptions",
    "Other",
]


@dataclass
class Expense:
    id: str
    amount: float
    category: str
    description: str
    date: str
    created_at: str
    source: str = "manual"


@dataclass
class Budget:
    id: str
    category: str
    amount: float
    month: str
    alert_threshold: float = 0.8


@dataclass
class MonthlyBreakdown:
    month: str
    total: float
    by_category: Dict[str, float]
    budget_status: Dict[str, Dict[str, Any]]


class FinanceTrackerService:
    """
    Service for tracking expenses, budgets, and generating spending insights.
    """

    def __init__(self, data_dir: Path = FINANCE_DATA_DIR):
        data_dir.mkdir(parents=True, exist_ok=True)
        self._data_dir = data_dir
        self._expenses_file = data_dir / "expenses.json"
        self._budgets_file = data_dir / "budgets.json"
        self._expenses: List[Expense] = []
        self._budgets: List[Budget] = []
        self._load()

    def _load(self) -> None:
        if self._expenses_file.exists():
            try:
                with open(self._expenses_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._expenses = [Expense(**e) for e in data]
            except Exception as e:
                logger.warning("Failed to load expenses: %s", e)
                self._expenses = []
        else:
            self._expenses = []

        if self._budgets_file.exists():
            try:
                with open(self._budgets_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._budgets = [Budget(**b) for b in data]
            except Exception as e:
                logger.warning("Failed to load budgets: %s", e)
                self._budgets = []
        else:
            self._budgets = []

    def _save_expenses(self) -> None:
        with open(self._expenses_file, "w", encoding="utf-8") as f:
            json.dump([asdict(e) for e in self._expenses], f, indent=2)

    def _save_budgets(self) -> None:
        with open(self._budgets_file, "w", encoding="utf-8") as f:
            json.dump([asdict(b) for b in self._budgets], f, indent=2)

    def parse_expense_input(self, text: str) -> Optional[Dict[str, Any]]:
        """
        Parse natural language expense input like:
        - "spent $50 on groceries yesterday"
        - "$30 lunch today"
        - "bought groceries for 45 dollars"
        """
        text = text.lower().strip()

        patterns = [
            r"(?:spent|paid|bought|purchased)?\s*\$?(\d+(?:\.\d{2})?)\s*(?:dollars?)?\s*(?:on|for)\s+([^\d]+?)(?:\s+(?:yesterday|today|last\s+\w+))?",
            r"(\d+(?:\.\d{2})?)\s*(?:dollars?)\s+(?:on|for)\s+([^\d]+)",
            r"\$\s*(\d+(?:\.\d{2})?)\s+(?:on\s+)?(.+?)(?:\s+(?:yesterday|today))?$",
        ]

        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                amount = float(match.group(1))
                description = match.group(2).strip()

                date_str = "today"
                if "yesterday" in text:
                    date_str = "yesterday"
                elif match.lastindex and match.lastindex >= 3 and match.group(3):
                    date_str = match.group(3).strip()

                category = self._infer_category(description)

                return {
                    "amount": amount,
                    "category": category,
                    "description": description,
                    "date": date_str,
                }

        return None

    def _infer_category(self, description: str) -> str:
        desc = description.lower()
        category_keywords = {
            "Groceries": ["grocery", "groceries", "supermarket", "food", "market"],
            "Dining": ["restaurant", "dinner", "lunch", "breakfast", "cafe", "coffee", "pizza", "burger"],
            "Transportation": ["uber", "lyft", "gas", "fuel", "taxi", "bus", "train", "metro", "parking", "toll"],
            "Utilities": ["electric", "water", "internet", "phone", "bill", "utility"],
            "Entertainment": ["movie", "netflix", "spotify", "game", "concert", " entertainment"],
            "Shopping": ["amazon", "shop", "store", "clothing", "clothes", "shoes"],
            "Healthcare": ["doctor", "pharmacy", "medicine", "hospital", "health", "dental"],
            "Housing": ["rent", "mortgage", "hoa", "insurance"],
            "Subscriptions": ["subscription", "membership", "monthly"],
        }

        for category, keywords in category_keywords.items():
            if any(kw in desc for kw in keywords):
                return category

        return "Other"

    def add_expense(
        self,
        amount: float,
        category: str,
        description: str,
        date: Optional[str] = None,
        source: str = "manual",
    ) -> Expense:
        now = _utc_now_iso()

        if date == "today":
            expense_date = datetime.now(timezone.utc).date().isoformat()
        elif date == "yesterday":
            expense_date = (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()
        elif date:
            try:
                expense_date = datetime.fromisoformat(date).date().isoformat()
            except:
                expense_date = datetime.now(timezone.utc).date().isoformat()
        else:
            expense_date = datetime.now(timezone.utc).date().isoformat()

        expense = Expense(
            id=f"exp_{datetime.now(timezone.utc).timestamp()}",
            amount=amount,
            category=category,
            description=description,
            date=expense_date,
            created_at=now,
            source=source,
        )

        self._expenses.append(expense)
        self._save_expenses()

        return expense

    def parse_and_add_expense(self, text: str) -> Optional[Expense]:
        parsed = self.parse_expense_input(text)
        if parsed:
            return self.add_expense(
                amount=parsed["amount"],
                category=parsed["category"],
                description=parsed["description"],
                date=parsed.get("date"),
            )
        return None

    def get_expenses(self, month: Optional[str] = None, category: Optional[str] = None) -> List[Expense]:
        result = self._expenses

        if month:
            result = [e for e in result if e.date.startswith(month)]

        if category:
            result = [e for e in result if e.category.lower() == category.lower()]

        return sorted(result, key=lambda e: e.date, reverse=True)

    def delete_expense(self, expense_id: str) -> bool:
        before = len(self._expenses)
        self._expenses = [e for e in self._expenses if e.id != expense_id]
        if len(self._expenses) < before:
            self._save_expenses()
            return True
        return False

    def set_budget(self, category: str, amount: float, month: str, alert_threshold: float = 0.8) -> Budget:
        existing_idx = None
        for i, b in enumerate(self._budgets):
            if b.category.lower() == category.lower() and b.month == month:
                existing_idx = i
                break

        budget = Budget(
            id=f"budget_{category.lower()}_{month}",
            category=category,
            amount=amount,
            month=month,
            alert_threshold=alert_threshold,
        )

        if existing_idx is not None:
            self._budgets[existing_idx] = budget
        else:
            self._budgets.append(budget)

        self._save_budgets()
        return budget

    def get_budgets(self, month: Optional[str] = None) -> List[Budget]:
        if month:
            return [b for b in self._budgets if b.month == month]
        return list(self._budgets)

    def get_monthly_breakdown(self, month: str) -> MonthlyBreakdown:
        expenses = self.get_expenses(month=month)
        budgets = self.get_budgets(month=month)

        by_category: Dict[str, float] = {}
        for expense in expenses:
            by_category[expense.category] = by_category.get(expense.category, 0) + expense.amount

        total = sum(by_category.values())

        budget_status: Dict[str, Dict[str, Any]] = {}
        for budget in budgets:
            spent = by_category.get(budget.category, 0)
            remaining = budget.amount - spent
            percent_used = (spent / budget.amount * 100) if budget.amount > 0 else 0
            budget_status[budget.category] = {
                "budget": budget.amount,
                "spent": spent,
                "remaining": remaining,
                "percent_used": percent_used,
                "alert": percent_used >= (budget.alert_threshold * 100),
            }

        return MonthlyBreakdown(
            month=month,
            total=total,
            by_category=by_category,
            budget_status=budget_status,
        )

    def get_spending_alerts(self, month: str) -> List[Dict[str, Any]]:
        breakdown = self.get_monthly_breakdown(month)
        alerts = []

        for category, status in breakdown.budget_status.items():
            if status["alert"]:
                alerts.append({
                    "type": "budget_warning",
                    "category": category,
                    "message": f"You've used {status['percent_used']:.0f}% of your {category} budget",
                    "spent": status["spent"],
                    "budget": status["budget"],
                    "remaining": status["remaining"],
                })

        return alerts

    def get_spending_trends(self, months: int = 6) -> List[Dict[str, Any]]:
        trends = []
        now = datetime.now(timezone.utc)

        for i in range(months):
            month_date = now - timedelta(days=30 * i)
            month = month_date.strftime("%Y-%m")
            breakdown = self.get_monthly_breakdown(month)
            trends.append({
                "month": month,
                "total": breakdown.total,
                "by_category": breakdown.by_category,
            })

        return list(reversed(trends))

    def get_categories(self) -> List[str]:
        return list(DEFAULT_CATEGORIES)

    def get_total_spent(self, month: Optional[str] = None) -> float:
        expenses = self.get_expenses(month=month)
        return sum(e.amount for e in expenses)
