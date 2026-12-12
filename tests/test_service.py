"""Unit tests for ExpenseService using InMemoryExpenseRepository."""

from datetime import date
from decimal import Decimal
import pytest

from expense_tracker.application.service import ExpenseService
from expense_tracker.domain.errors import ValidationError


def test_add_and_list_sorted_by_date_then_id(expense_service: ExpenseService) -> None:
    e1 = expense_service.add_expense("2026-03-10", " Food ", "12.50", "Campus lunch")
    e2 = expense_service.add_expense("2026-03-05", "transport", "20", "Bus card")
    e3 = expense_service.add_expense("2026-03-10", "FOOD", "4.25", "Coffee")

    assert e1.id == 1
    assert e1.category == "food"
    assert e1.amount == Decimal("12.50")
    assert e2.id == 2
    assert e3.id == 3

    listed = expense_service.list_expenses()
    assert [e.id for e in listed] == [2, 1, 3]
    assert listed[0].date == date(2026, 3, 5)
    assert listed[1].date == date(2026, 3, 10)
    assert listed[2].date == date(2026, 3, 10)


def test_list_combined_filters(expense_service: ExpenseService) -> None:
    expense_service.add_expense("2026-02-28", "food", "10.00", "Feb dinner")
    expense_service.add_expense("2026-03-05", "transport", "20.00", "Bus card")
    expense_service.add_expense("2026-03-10", "Food", "12.50", "Campus lunch")
    expense_service.add_expense("2026-03-20", "food", "30.00", "Groceries")

    by_cat_and_range = expense_service.list_expenses(
        category_raw="FOOD",
        date_from_raw="2026-03-08",
        date_to_raw="2026-03-15",
    )
    assert len(by_cat_and_range) == 1
    assert by_cat_and_range[0].description == "Campus lunch"

    by_month_and_from = expense_service.list_expenses(
        month_raw="2026-03",
        date_from_raw="2026-03-10",
    )
    assert [e.description for e in by_month_and_from] == ["Campus lunch", "Groceries"]


def test_list_rejects_inverted_date_range(expense_service: ExpenseService) -> None:
    with pytest.raises(ValidationError):
        expense_service.list_expenses(
            date_from_raw="2026-03-31",
            date_to_raw="2026-03-01",
        )


def test_set_budget_replaces_existing_and_summary_calculates_remaining(
    expense_service: ExpenseService,
) -> None:
    expense_service.add_expense("2026-03-10", " Food ", "12.50", "Campus lunch")
    expense_service.add_expense("2026-03-05", "transport", "20.00", "Bus card")
    expense_service.add_expense("2026-03-18", "books", "15.00", "Textbook")

    expense_service.set_budget("2026-03", "FOOD", "80.00")
    expense_service.set_budget("2026-03", "food", "100.00")  # replaces 80.00
    expense_service.set_budget("2026-03", "transport", "15.00")
    expense_service.set_budget("2026-03", "utilities", "50.00")  # zero spend

    summary = expense_service.monthly_summary("2026-03")
    assert summary.month == "2026-03"
    assert summary.total_spent == Decimal("47.50")

    by_cat = {c.category: c for c in summary.categories}
    assert list(by_cat.keys()) == ["books", "food", "transport", "utilities"]

    assert by_cat["books"].spent == Decimal("15.00")
    assert by_cat["books"].budget is None
    assert by_cat["books"].remaining is None

    assert by_cat["food"].spent == Decimal("12.50")
    assert by_cat["food"].budget == Decimal("100.00")
    assert by_cat["food"].remaining == Decimal("87.50")

    assert by_cat["transport"].spent == Decimal("20.00")
    assert by_cat["transport"].budget == Decimal("15.00")
    assert by_cat["transport"].remaining == Decimal("-5.00")

    assert by_cat["utilities"].spent == Decimal("0.00")
    assert by_cat["utilities"].budget == Decimal("50.00")
    assert by_cat["utilities"].remaining == Decimal("50.00")


def test_summary_empty_month(expense_service: ExpenseService) -> None:
    summary = expense_service.monthly_summary("2026-04")
    assert summary.categories == []
    assert summary.total_spent == Decimal("0.00")


def test_summary_with_warn_threshold_flags_categories(
    expense_service: ExpenseService,
) -> None:
    expense_service.add_expense("2026-03-01", "food", "80.00", "Groceries")
    expense_service.add_expense("2026-03-02", "transport", "30.00", "Pass")
    expense_service.add_expense("2026-03-03", "leisure", "20.00", "Cinema")
    expense_service.add_expense("2026-03-04", "books", "15.00", "Novel")

    expense_service.set_budget("2026-03", "food", "100.00")       # 80% -> WARNING
    expense_service.set_budget("2026-03", "transport", "25.00")  # 120% -> EXCEEDED
    expense_service.set_budget("2026-03", "leisure", "100.00")   # 20% -> OK

    summary = expense_service.monthly_summary("2026-03", warn_threshold_raw="80")
    by_cat = {c.category: c for c in summary.categories}

    assert summary.warn_threshold == Decimal("80.00")
    assert by_cat["food"].status == "WARNING"
    assert by_cat["transport"].status == "EXCEEDED"
    assert by_cat["leisure"].status == "OK"
    assert by_cat["books"].status == "-"


def test_summary_stays_exact_at_maximum_amounts(expense_service: ExpenseService) -> None:
    # v1.1.1: the amount cap keeps every sum far below Decimal's 28-digit precision.
    expense_service.add_expense("2026-03-01", "rent", "999999999.99", "Max 1")
    expense_service.add_expense("2026-03-02", "rent", "999999999.99", "Max 2")
    expense_service.set_budget("2026-03", "rent", "999999999.99")

    summary = expense_service.monthly_summary("2026-03")
    assert summary.total_spent == Decimal("1999999999.98")
    assert summary.categories[0].remaining == Decimal("-999999999.99")
