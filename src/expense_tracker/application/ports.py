"""Port protocols decoupling application logic from infrastructure."""

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Protocol

from expense_tracker.domain.models import Budget, Expense


class ExpenseRepository(Protocol):
    """Persistence contract for expenses and monthly budgets."""

    def add_expense(
        self,
        expense_date: date,
        category: str,
        amount: Decimal,
        description: str,
    ) -> Expense: ...

    def add_expenses_bulk(
        self,
        items: list[tuple[date, str, Decimal, str]],
    ) -> list[Expense]: ...

    def list_expenses(self) -> list[Expense]: ...

    def set_budget(self, month: str, category: str, amount: Decimal) -> Budget: ...

    def get_budgets_for_month(self, month: str) -> dict[str, Decimal]: ...


class ExpenseSerializer(Protocol):
    """Strategy contract for importing and exporting expenses."""

    def export_expenses(self, expenses: list[Expense], output_path: Path) -> int: ...

    def parse_expenses(
        self, input_path: Path
    ) -> list[tuple[date, str, Decimal, str]]: ...
