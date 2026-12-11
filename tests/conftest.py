"""Shared pytest fixtures and in-memory test doubles."""

from datetime import date
from decimal import Decimal
import pytest

from expense_tracker.application.service import ExpenseService
from expense_tracker.domain.models import Budget, Expense


class InMemoryExpenseRepository:
    """Fast, deterministic in-memory ExpenseRepository for unit tests."""

    def __init__(self) -> None:
        self._next_id = 1
        self._expenses: list[Expense] = []
        self._budgets: dict[str, dict[str, Decimal]] = {}

    def add_expense(
        self,
        expense_date: date,
        category: str,
        amount: Decimal,
        description: str,
    ) -> Expense:
        expense = Expense(
            id=self._next_id,
            date=expense_date,
            category=category,
            amount=amount,
            description=description,
        )
        self._next_id += 1
        self._expenses.append(expense)
        return expense

    def add_expenses_bulk(
        self,
        items: list[tuple[date, str, Decimal, str]],
    ) -> list[Expense]:
        created: list[Expense] = []
        for expense_date, category, amount, description in items:
            created.append(
                self.add_expense(expense_date, category, amount, description)
            )
        return created

    def list_expenses(self) -> list[Expense]:
        return list(self._expenses)

    def set_budget(self, month: str, category: str, amount: Decimal) -> Budget:
        self._budgets.setdefault(month, {})[category] = amount
        return Budget(month=month, category=category, amount=amount)

    def get_budgets_for_month(self, month: str) -> dict[str, Decimal]:
        return dict(self._budgets.get(month, {}))


@pytest.fixture
def memory_repo() -> InMemoryExpenseRepository:
    return InMemoryExpenseRepository()


@pytest.fixture
def expense_service(memory_repo: InMemoryExpenseRepository) -> ExpenseService:
    return ExpenseService(repository=memory_repo)
