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


# --- v1.1.1 hotfix regression tests (evidence/07-independent-review-hotfix.md, D2-D3) ---


def test_parse_rejects_unclosed_quote_instead_of_swallowing_rows(tmp_path: Path) -> None:
    # v1.1.0 accepted this file as ONE expense whose description contained the next two rows.
    bad_csv = tmp_path / "unclosed_quote.csv"
    bad_csv.write_text(
        "date,category,amount,description\n"
        '2026-03-01,food,1.00,"Lunch\n'
        "2026-03-02,food,2.00,Dinner\n"
        "2026-03-03,food,3.00,Snack\n",
        encoding="utf-8",
        newline="",
    )
    with pytest.raises(ImportErrorData, match="malformed CSV"):
        CsvExpenseSerializer().parse_expenses(bad_csv)


def test_parse_rejects_text_after_closing_quote(tmp_path: Path) -> None:
    bad_csv = tmp_path / "text_after_quote.csv"
    bad_csv.write_text(
        'date,category,amount,description\n2026-03-01,food,1.00,"Lunch"x\n',
        encoding="utf-8",
        newline="",
    )
    with pytest.raises(ImportErrorData, match="malformed CSV .* near line 2"):
        CsvExpenseSerializer().parse_expenses(bad_csv)


def test_parse_reports_oversized_field_without_traceback(tmp_path: Path) -> None:
    # v1.1.0 let csv.Error ("field larger than field limit") escape as a traceback.
    bad_csv = tmp_path / "oversized_field.csv"
    bad_csv.write_text(
        "date,category,amount,description\n2026-03-01,food,1.00," + "x" * 200_000 + "\n",
        encoding="utf-8",
        newline="",
    )
    with pytest.raises(ImportErrorData, match="malformed CSV"):
        CsvExpenseSerializer().parse_expenses(bad_csv)


def test_row_numbers_are_physical_line_numbers_with_blank_lines(tmp_path: Path) -> None:
    # v1.1.0 counted records, so the invalid row on line 4 was reported as "Row 3".
    bad_csv = tmp_path / "blank_line.csv"
    bad_csv.write_text(
        "date,category,amount,description\n"
        "2026-03-01,food,1.00,ok\n"
        "\n"
        "2026-03-99,food,1.00,bad\n",
        encoding="utf-8",
        newline="",
    )
    with pytest.raises(ImportErrorData) as exc_info:
        CsvExpenseSerializer().parse_expenses(bad_csv)
    assert "Row 4:" in str(exc_info.value)


def test_quoted_multiline_description_is_still_accepted(tmp_path: Path) -> None:
    ok_csv = tmp_path / "multiline.csv"
    ok_csv.write_text(
        'date,category,amount,description\n2026-03-01,food,1.00,"Two\nlines"\n',
        encoding="utf-8",
        newline="",
    )
    assert CsvExpenseSerializer().parse_expenses(ok_csv) == [
        (date(2026, 3, 1), "food", Decimal("1.00"), "Two\nlines")
    ]
