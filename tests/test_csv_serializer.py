"""Unit tests for CsvExpenseSerializer."""

from datetime import date
from decimal import Decimal
from pathlib import Path
import pytest

from expense_tracker.domain.errors import ImportErrorData
from expense_tracker.domain.models import Expense
from expense_tracker.infrastructure.csv_serializer import CsvExpenseSerializer


def test_export_and_parse_roundtrip_ignores_id(tmp_path: Path) -> None:
    serializer = CsvExpenseSerializer()
    out_csv = tmp_path / "exports" / "expenses.csv"
    expenses = [
        Expense(10, date(2026, 3, 5), "transport", Decimal("20.00"), "Bus card"),
        Expense(11, date(2026, 3, 10), "food", Decimal("12.50"), "Campus, lunch"),
    ]

    count = serializer.export_expenses(expenses, out_csv)
    assert count == 2
    lines = out_csv.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "id,date,category,amount,description"
    assert lines[1] == "10,2026-03-05,transport,20.00,Bus card"
    assert lines[2] == '11,2026-03-10,food,12.50,"Campus, lunch"'

    parsed = serializer.parse_expenses(out_csv)
    assert parsed == [
        (date(2026, 3, 5), "transport", Decimal("20.00"), "Bus card"),
        (date(2026, 3, 10), "food", Decimal("12.50"), "Campus, lunch"),
    ]


def test_parse_missing_or_empty_file_raises(tmp_path: Path) -> None:
    serializer = CsvExpenseSerializer()
    with pytest.raises(ImportErrorData, match="not found"):
        serializer.parse_expenses(tmp_path / "missing.csv")

    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("", encoding="utf-8")
    with pytest.raises(ImportErrorData, match="empty"):
        serializer.parse_expenses(empty_csv)


def test_parse_rejects_bad_headers(tmp_path: Path) -> None:
    serializer = CsvExpenseSerializer()
    missing_col = tmp_path / "missing_col.csv"
    missing_col.write_text("date,category,amount\n2026-03-10,food,10.00\n", encoding="utf-8")
    with pytest.raises(ImportErrorData, match="missing required column"):
        serializer.parse_expenses(missing_col)

    extra_col = tmp_path / "extra_col.csv"
    extra_col.write_text(
        "date,category,amount,description,unknown\n2026-03-10,food,10.00,Lunch,x\n",
        encoding="utf-8",
    )
    with pytest.raises(ImportErrorData, match="unsupported column"):
        serializer.parse_expenses(extra_col)


def test_parse_reports_exact_failing_row_numbers_and_column_mismatches(
    tmp_path: Path,
) -> None:
    serializer = CsvExpenseSerializer()
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text(
        "date,category,amount,description\n"
        "2026-03-12,food,9.50,Valid row\n"
        "2026-03-99,food,-3.00,Invalid row\n"
        "2026-03-14,food,5.00,Extra,col\n",
        encoding="utf-8",
    )
    with pytest.raises(ImportErrorData) as exc_info:
        serializer.parse_expenses(bad_csv)

    msg = str(exc_info.value)
    assert "Row 3:" in msg
    assert "Row 4:" in msg
