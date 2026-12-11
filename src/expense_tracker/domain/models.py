"""Immutable domain models for Expense Tracker."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Expense:
    """A single recorded expense."""

    id: int
    date: date
    category: str
    amount: Decimal
    description: str


@dataclass(frozen=True)
class Budget:
    """A monthly spending budget for a normalized category."""

    month: str
    category: str
    amount: Decimal


@dataclass(frozen=True)
class ExpenseFilter:
    """Optional filter criteria for listing or exporting expenses."""

    category: str | None = None
    month: str | None = None
    date_from: date | None = None
    date_to: date | None = None


@dataclass(frozen=True)
class CategorySummary:
    """Monthly spending summary for a single category."""

    category: str
    spent: Decimal
    budget: Decimal | None
    remaining: Decimal | None
    status: str | None = None


@dataclass(frozen=True)
class MonthlySummary:
    """Aggregated monthly spending and budget summary."""

    month: str
    categories: list[CategorySummary]
    total_spent: Decimal
    warn_threshold: Decimal | None = None
