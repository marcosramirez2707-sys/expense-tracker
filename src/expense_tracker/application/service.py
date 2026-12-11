"""Application service implementing Expense Tracker use cases."""

from decimal import Decimal
from pathlib import Path

from expense_tracker.application.ports import ExpenseRepository, ExpenseSerializer
from expense_tracker.domain.errors import DomainError
from expense_tracker.domain.models import (
    Budget,
    CategorySummary,
    Expense,
    MonthlySummary,
)
from expense_tracker.domain.validators import (
    normalize_category,
    normalize_description,
    parse_amount,
    parse_date,
    parse_month,
    parse_warn_threshold,
    validate_date_range,
)

_ZERO = Decimal("0.00")


class ExpenseService:
    """Coordinates domain validation, persistence, and serialization."""

    def __init__(
        self,
        repository: ExpenseRepository,
        serializer: ExpenseSerializer | None = None,
    ) -> None:
        self._repository = repository
        self._serializer = serializer

    def add_expense(
        self,
        date_raw: str,
        category_raw: str,
        amount_raw: str | Decimal,
        description_raw: str,
    ) -> Expense:
        """Validate and persist a single expense."""
        expense_date = parse_date(date_raw, field_name="date")
        category = normalize_category(category_raw)
        amount = parse_amount(amount_raw, field_name="amount")
        description = normalize_description(description_raw)
        return self._repository.add_expense(
            expense_date=expense_date,
            category=category,
            amount=amount,
            description=description,
        )

    def list_expenses(
        self,
        category_raw: str | None = None,
        month_raw: str | None = None,
        date_from_raw: str | None = None,
        date_to_raw: str | None = None,
    ) -> list[Expense]:
        """Return stored expenses matching all provided filters, sorted by date then id."""
        category = (
            normalize_category(category_raw) if category_raw is not None else None
        )
        month = parse_month(month_raw, field_name="month") if month_raw is not None else None
        date_from = (
            parse_date(date_from_raw, field_name="--from")
            if date_from_raw is not None
            else None
        )
        date_to = (
            parse_date(date_to_raw, field_name="--to")
            if date_to_raw is not None
            else None
        )
        validate_date_range(date_from, date_to)

        expenses = self._repository.list_expenses()
        filtered: list[Expense] = []
        for exp in expenses:
            if category is not None and exp.category != category:
                continue
            if month is not None and exp.date.strftime("%Y-%m") != month:
                continue
            if date_from is not None and exp.date < date_from:
                continue
            if date_to is not None and exp.date > date_to:
                continue
            filtered.append(exp)

        filtered.sort(key=lambda e: (e.date, e.id))
        return filtered

    def set_budget(
        self,
        month_raw: str,
        category_raw: str,
        amount_raw: str | Decimal,
    ) -> Budget:
        """Set or replace a monthly budget for a category."""
        month = parse_month(month_raw, field_name="month")
        category = normalize_category(category_raw)
        amount = parse_amount(amount_raw, field_name="amount")
        return self._repository.set_budget(
            month=month,
            category=category,
            amount=amount,
        )

    def monthly_summary(
        self,
        month_raw: str,
        warn_threshold_raw: str | Decimal | None = None,
    ) -> MonthlySummary:
        """Compute per-category spending, budget, remaining amount, and optional alert status."""
        month = parse_month(month_raw, field_name="month")
        warn_threshold = (
            parse_warn_threshold(warn_threshold_raw)
            if warn_threshold_raw is not None
            else None
        )
        month_expenses = self.list_expenses(month_raw=month)
        budgets = self._repository.get_budgets_for_month(month)

        spent_by_category: dict[str, Decimal] = {}
        total_spent = _ZERO
        for exp in month_expenses:
            spent_by_category[exp.category] = (
                spent_by_category.get(exp.category, _ZERO) + exp.amount
            )
            total_spent += exp.amount

        all_categories = sorted(set(spent_by_category.keys()) | set(budgets.keys()))
        summaries: list[CategorySummary] = []
        for cat in all_categories:
            spent = spent_by_category.get(cat, _ZERO)
            budget = budgets.get(cat)
            remaining = (budget - spent) if budget is not None else None
            status: str | None = None
            if warn_threshold is not None:
                if budget is None:
                    status = "-"
                elif spent > budget:
                    status = "EXCEEDED"
                elif (spent * Decimal("100")) >= (budget * warn_threshold):
                    status = "WARNING"
                else:
                    status = "OK"
            summaries.append(
                CategorySummary(
                    category=cat,
                    spent=spent,
                    budget=budget,
                    remaining=remaining,
                    status=status,
                )
            )

        return MonthlySummary(
            month=month,
            categories=summaries,
            total_spent=total_spent,
            warn_threshold=warn_threshold,
        )

    def export_expenses(
        self,
        output_path: Path,
        category_raw: str | None = None,
        month_raw: str | None = None,
        date_from_raw: str | None = None,
        date_to_raw: str | None = None,
    ) -> int:
        """Export filtered expenses using the configured serializer."""
        if self._serializer is None:
            raise DomainError("No expense serializer configured for export.")
        expenses = self.list_expenses(
            category_raw=category_raw,
            month_raw=month_raw,
            date_from_raw=date_from_raw,
            date_to_raw=date_to_raw,
        )
        return self._serializer.export_expenses(expenses, output_path)

    def import_expenses(self, input_path: Path) -> list[Expense]:
        """Atomically parse and import expenses using the configured serializer."""
        if self._serializer is None:
            raise DomainError("No expense serializer configured for import.")
        parsed_items = self._serializer.parse_expenses(input_path)
        if not parsed_items:
            return []
        return self._repository.add_expenses_bulk(parsed_items)
