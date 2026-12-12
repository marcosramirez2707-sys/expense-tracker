"""Unit tests for pure domain validators."""

from datetime import date
from decimal import Decimal
import pytest

from expense_tracker.domain.errors import ValidationError
from expense_tracker.domain.validators import (
    format_money,
    normalize_category,
    normalize_description,
    parse_amount,
    parse_date,
    parse_month,
    parse_warn_threshold,
    validate_date_range,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-03-15", date(2026, 3, 15)),
        ("2024-02-29", date(2024, 2, 29)),
        ("  2026-01-01  ", date(2026, 1, 1)),
    ],
)
def test_parse_date_valid(raw: str, expected: date) -> None:
    assert parse_date(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "2026-02-30",
        "2025-02-29",
        "15-03-2026",
        "2026/03/15",
        "2026-3-5",
        "",
        "   ",
        "not-a-date",
    ],
)
def test_parse_date_invalid(raw: str) -> None:
    with pytest.raises(ValidationError):
        parse_date(raw)


@pytest.mark.parametrize("raw", ["2026-03", "2026-12", " 2026-01 "])
def test_parse_month_valid(raw: str) -> None:
    assert parse_month(raw) == raw.strip()


@pytest.mark.parametrize(
    "raw",
    ["2026-13", "2026-00", "2026-3", "03-2026", "2026/03", "", "   "],
)
def test_parse_month_invalid(raw: str) -> None:
    with pytest.raises(ValidationError):
        parse_month(raw)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0.01", Decimal("0.01")),
        ("15", Decimal("15.00")),
        ("42.5", Decimal("42.50")),
        ("1200.99", Decimal("1200.99")),
        ("  12.50  ", Decimal("12.50")),
        (Decimal("7.5"), Decimal("7.50")),
    ],
)
def test_parse_amount_valid(raw: str | Decimal, expected: Decimal) -> None:
    result = parse_amount(raw)
    assert isinstance(result, Decimal)
    assert result == expected
    assert format_money(result) == f"{expected:.2f}"


@pytest.mark.parametrize(
    "raw",
    [
        "0",
        "0.00",
        "-5.00",
        "12.345",
        "12.500",
        "NaN",
        "inf",
        "-inf",
        "1e2",
        "+10",
        "abc",
        "",
        "   ",
        Decimal("0"),
        Decimal("-1.00"),
        Decimal("1.234"),
        Decimal("NaN"),
        Decimal("Infinity"),
    ],
)
def test_parse_amount_invalid(raw: str | Decimal) -> None:
    with pytest.raises(ValidationError):
        parse_amount(raw)


def test_parse_amount_rejects_float() -> None:
    with pytest.raises(ValidationError):
        parse_amount(12.50)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Food", "food"),
        ("  Transport ", "transport"),
        ("FOOD", "food"),
        ("rent-home", "rent-home"),
    ],
)
def test_normalize_category_valid(raw: str, expected: str) -> None:
    assert normalize_category(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "\t\n"])
def test_normalize_category_invalid(raw: str) -> None:
    with pytest.raises(ValidationError):
        normalize_category(raw)


def test_normalize_description_valid_and_invalid() -> None:
    assert normalize_description("  Lunch at campus  ") == "Lunch at campus"
    with pytest.raises(ValidationError):
        normalize_description("")
    with pytest.raises(ValidationError):
        normalize_description("   ")


def test_validate_date_range() -> None:
    validate_date_range(date(2026, 3, 1), date(2026, 3, 31))
    validate_date_range(date(2026, 3, 15), date(2026, 3, 15))
    validate_date_range(None, date(2026, 3, 31))
    validate_date_range(date(2026, 3, 1), None)

    with pytest.raises(ValidationError):
        validate_date_range(date(2026, 3, 31), date(2026, 3, 1))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("80", Decimal("80.00")),
        ("99.5", Decimal("99.50")),
        ("100", Decimal("100.00")),
        ("0.01", Decimal("0.01")),
    ],
)
def test_parse_warn_threshold_valid(raw: str, expected: Decimal) -> None:
    assert parse_warn_threshold(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["0", "-10", "100.01", "150", "abc", "", "99999999999999999999999999999"],
)
def test_parse_warn_threshold_invalid(raw: str) -> None:
    with pytest.raises(ValidationError):
        parse_warn_threshold(raw)


# --- v1.1.1 hotfix regression tests (evidence/07-independent-review-hotfix.md, D1) ---


def test_parse_amount_accepts_maximum() -> None:
    assert parse_amount("999999999.99") == Decimal("999999999.99")


@pytest.mark.parametrize(
    "raw",
    [
        "1000000000",  # one cent above the maximum
        "99999999999999999999999999999",  # raised decimal.InvalidOperation in v1.1.0
        Decimal("1E+30"),
    ],
)
def test_parse_amount_rejects_values_above_maximum(raw: str | Decimal) -> None:
    with pytest.raises(ValidationError, match="must not exceed 999999999.99"):
        parse_amount(raw)
