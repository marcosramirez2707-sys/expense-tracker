"""Pure validation and normalization functions for domain inputs."""

from datetime import date
from decimal import Decimal, InvalidOperation
import re

from expense_tracker.domain.errors import ValidationError

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_AMOUNT_RE = re.compile(r"^\d+(?:\.\d{1,2})?$")
_TWO_PLACES = Decimal("0.01")
# Upper bound for amounts and budgets (REQ-01, REQ-04). It keeps every value and sum far
# below Decimal's default 28-digit precision, so quantize() and totals stay exact.
MAX_AMOUNT = Decimal("999999999.99")


def parse_date(raw: str, field_name: str = "date") -> date:
    """Parse a strict ISO date string (YYYY-MM-DD)."""
    if not isinstance(raw, str):
        raise ValidationError(f"Invalid {field_name}: expected YYYY-MM-DD string.")
    cleaned = raw.strip()
    if not _DATE_RE.match(cleaned):
        raise ValidationError(
            f"Invalid {field_name} '{raw}': must match YYYY-MM-DD."
        )
    try:
        return date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValidationError(
            f"Invalid {field_name} '{raw}': not a valid calendar date."
        ) from exc


def parse_month(raw: str, field_name: str = "month") -> str:
    """Validate a strict year-month string (YYYY-MM)."""
    if not isinstance(raw, str):
        raise ValidationError(f"Invalid {field_name}: expected YYYY-MM string.")
    cleaned = raw.strip()
    if not _MONTH_RE.match(cleaned):
        raise ValidationError(
            f"Invalid {field_name} '{raw}': must match YYYY-MM with month 01-12."
        )
    return cleaned


def parse_amount(raw: str | Decimal, field_name: str = "amount") -> Decimal:
    """Parse and validate a positive monetary amount (max 2 decimals, max MAX_AMOUNT)."""
    value = _parse_positive_decimal(raw, field_name)
    if value > MAX_AMOUNT:
        raise ValidationError(
            f"Invalid {field_name} '{raw}': must not exceed {MAX_AMOUNT}."
        )
    return value.quantize(_TWO_PLACES)


def _parse_positive_decimal(raw: str | Decimal, field_name: str) -> Decimal:
    """Parse a positive decimal with at most 2 decimal places, without range limits.

    The value is returned unquantized: callers check their upper bound first, because
    quantize() raises decimal.InvalidOperation for values with more than 28 digits.
    """
    if isinstance(raw, bool) or isinstance(raw, float):
        raise ValidationError(
            f"Invalid {field_name}: floating-point values are not permitted; use string or Decimal."
        )

    if isinstance(raw, Decimal):
        if not raw.is_finite():
            raise ValidationError(f"Invalid {field_name}: must be a finite number.")
        exponent = raw.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -2:
            raise ValidationError(
                f"Invalid {field_name} '{raw}': at most 2 decimal places allowed."
            )
        value = raw
    elif isinstance(raw, str):
        cleaned = raw.strip()
        if not _AMOUNT_RE.match(cleaned):
            raise ValidationError(
                f"Invalid {field_name} '{raw}': must be a positive decimal with up to 2 decimal places."
            )
        try:
            value = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValidationError(
                f"Invalid {field_name} '{raw}': not a valid decimal number."
            ) from exc
    else:
        raise ValidationError(
            f"Invalid {field_name}: must be a positive decimal string or Decimal."
        )

    if value <= Decimal("0"):
        raise ValidationError(
            f"Invalid {field_name} '{raw}': must be greater than zero."
        )
    return value


def normalize_category(raw: str) -> str:
    """Trim whitespace and lowercase a category name; reject empty values."""
    if not isinstance(raw, str):
        raise ValidationError("Invalid category: must be a non-empty string.")
    cleaned = raw.strip().lower()
    if not cleaned:
        raise ValidationError("Invalid category: must not be empty or whitespace.")
    return cleaned


def normalize_description(raw: str) -> str:
    """Trim surrounding whitespace from a description; reject empty values."""
    if not isinstance(raw, str):
        raise ValidationError("Invalid description: must be a non-empty string.")
    cleaned = raw.strip()
    if not cleaned:
        raise ValidationError("Invalid description: must not be empty or whitespace.")
    return cleaned


def validate_date_range(date_from: date | None, date_to: date | None) -> None:
    """Ensure that an optional [date_from, date_to] range is not inverted."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise ValidationError(
            f"Invalid date range: --from ({date_from.isoformat()}) cannot be after --to ({date_to.isoformat()})."
        )


def format_money(amount: Decimal) -> str:
    """Format a Decimal monetary amount consistently to 2 decimal places."""
    return f"{amount.quantize(_TWO_PLACES):.2f}"


def parse_warn_threshold(raw: str | Decimal) -> Decimal:
    """Parse a budget warning threshold percentage in (0, 100] with up to 2 decimals."""
    value = _parse_positive_decimal(raw, field_name="warn-threshold")
    if value > Decimal("100"):
        raise ValidationError(
            f"Invalid warn-threshold '{raw}': must be between 0.01 and 100."
        )
    return value.quantize(_TWO_PLACES)
