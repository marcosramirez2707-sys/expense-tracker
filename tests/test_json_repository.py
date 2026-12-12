"""Tests for JsonExpenseRepository persistence, precision, and corruption handling."""

from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import pytest

from expense_tracker.domain.errors import StorageError
from expense_tracker.infrastructure.json_repository import JsonExpenseRepository


def test_creates_parent_directories_and_persists_across_reloads(tmp_path: Path) -> None:
    data_file = tmp_path / "nested" / "dir" / "expenses.json"
    repo1 = JsonExpenseRepository(data_file)

    assert repo1.list_expenses() == []
    assert not data_file.exists()

    e1 = repo1.add_expense(date(2026, 3, 10), "food", Decimal("12.50"), "Campus lunch")
    b1 = repo1.set_budget("2026-03", "food", Decimal("100.00"))

    assert data_file.exists()
    assert e1.id == 1
    assert b1.amount == Decimal("100.00")

    # Verify JSON stores amounts as strings (REQ-10)
    raw = json.loads(data_file.read_text(encoding="utf-8"))
    assert raw["next_id"] == 2
    assert raw["expenses"][0]["amount"] == "12.50"
    assert raw["budgets"]["2026-03"]["food"] == "100.00"

    # Reload from fresh instance
    repo2 = JsonExpenseRepository(data_file)
    reloaded = repo2.list_expenses()
    assert len(reloaded) == 1
    assert reloaded[0] == e1
    assert isinstance(reloaded[0].amount, Decimal)
    assert repo2.get_budgets_for_month("2026-03") == {"food": Decimal("100.00")}


def test_bulk_add_assigns_sequential_ids(tmp_path: Path) -> None:
    data_file = tmp_path / "expenses.json"
    repo = JsonExpenseRepository(data_file)
    repo.add_expense(date(2026, 3, 1), "food", Decimal("5.00"), "Snack")

    added = repo.add_expenses_bulk(
        [
            (date(2026, 3, 2), "transport", Decimal("3.50"), "Metro"),
            (date(2026, 3, 3), "books", Decimal("25.00"), "Novel"),
        ]
    )
    assert [e.id for e in added] == [2, 3]
    assert len(repo.list_expenses()) == 3


@pytest.mark.parametrize(
    "bad_content",
    [
        "{not valid json",
        "[]",
        '{"next_id": "one", "expenses": [], "budgets": {}}',
        '{"next_id": 1, "expenses": "not-a-list", "budgets": {}}',
        '{"next_id": 1, "expenses": [], "budgets": []}',
        '{"next_id": 2, "expenses": [{"id": 1, "date": "bad", "category": "food", "amount": "10.00", "description": "x"}], "budgets": {}}',
        pytest.param(
            '{"next_id": 2, "expenses": [{"id": 1, "date": "2026-03-10", "category": "food", "amount": "1234567890123456789012345678901", "description": "x"}], "budgets": {}}',
            id="amount-above-maximum",  # raised decimal.InvalidOperation in v1.1.0
        ),
    ],
)
def test_corrupted_storage_raises_without_overwriting(
    tmp_path: Path, bad_content: str
) -> None:
    data_file = tmp_path / "corrupted.json"
    data_file.write_text(bad_content, encoding="utf-8")

    repo = JsonExpenseRepository(data_file)
    with pytest.raises(StorageError):
        repo.list_expenses()

    # Must not overwrite or modify the corrupted file (REQ-11)
    assert data_file.read_text(encoding="utf-8") == bad_content


# --- v1.1.1 hotfix regression test (evidence/07-independent-review-hotfix.md, D4) ---


def test_deeply_nested_json_is_reported_as_corrupted(tmp_path: Path) -> None:
    # v1.1.0 let RecursionError escape from json.loads as a traceback.
    data_file = tmp_path / "nested.json"
    content = "[" * 100_000 + "]" * 100_000
    data_file.write_text(content, encoding="utf-8")

    with pytest.raises(StorageError, match="nesting"):
        JsonExpenseRepository(data_file).list_expenses()
    assert data_file.read_text(encoding="utf-8") == content
