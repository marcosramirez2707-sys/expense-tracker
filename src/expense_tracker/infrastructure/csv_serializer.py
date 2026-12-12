"""CSV serializer with strict header and atomic row validation."""

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path

from expense_tracker.domain.errors import ImportErrorData, StorageError, ValidationError
from expense_tracker.domain.models import Expense
from expense_tracker.domain.validators import (
    format_money,
    normalize_category,
    normalize_description,
    parse_amount,
    parse_date,
)

EXPORT_HEADERS = ("id", "date", "category", "amount", "description")
REQUIRED_COLUMNS = frozenset({"date", "category", "amount", "description"})
ALLOWED_COLUMNS = REQUIRED_COLUMNS | {"id"}


class CsvExpenseSerializer:
    """Exports expenses to CSV and parses/validates CSV imports atomically."""

    def export_expenses(self, expenses: list[Expense], output_path: Path) -> int:
        target = Path(output_path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(EXPORT_HEADERS)
                for exp in expenses:
                    writer.writerow(
                        [
                            exp.id,
                            exp.date.isoformat(),
                            exp.category,
                            format_money(exp.amount),
                            exp.description,
                        ]
                    )
        except OSError as exc:
            raise StorageError(f"Unable to write CSV file '{target}': {exc}") from exc
        return len(expenses)

    def parse_expenses(
        self, input_path: Path
    ) -> list[tuple[date, str, Decimal, str]]:
        source = Path(input_path)
        if not source.exists():
            raise ImportErrorData(f"CSV input file not found: '{source}'.")
        if not source.is_file():
            raise ImportErrorData(f"CSV input path is not a file: '{source}'.")

        last_line = 0  # physical line of the last record read without a CSV syntax error
        try:
            with source.open("r", encoding="utf-8-sig", newline="") as handle:
                # strict=True rejects malformed CSV syntax (e.g. an unclosed quote). Without
                # it, the csv module silently merges the following lines into one field.
                reader = csv.DictReader(handle, strict=True)
                if reader.fieldnames is None:
                    raise ImportErrorData(
                        f"CSV file '{source}' is empty or missing a header row."
                    )

                cleaned_headers = [h.strip() for h in reader.fieldnames]
                if len(set(cleaned_headers)) != len(cleaned_headers):
                    raise ImportErrorData(
                        f"CSV header in '{source}' contains duplicate columns."
                    )

                header_set = set(cleaned_headers)
                missing = sorted(REQUIRED_COLUMNS - header_set)
                if missing:
                    raise ImportErrorData(
                        f"CSV header in '{source}' is missing required column(s): {', '.join(missing)}."
                    )
                extra = sorted(header_set - ALLOWED_COLUMNS)
                if extra:
                    raise ImportErrorData(
                        f"CSV header in '{source}' contains unsupported column(s): {', '.join(extra)}."
                    )

                reader.fieldnames = cleaned_headers
                last_line = reader.line_num

                parsed: list[tuple[date, str, Decimal, str]] = []
                row_errors: list[str] = []

                for row in reader:
                    # Physical line number (header = 1), so blank lines do not shift it.
                    # For a quoted multi-line field it is the line where the record ends.
                    row_num = last_line = reader.line_num
                    if None in row:
                        row_errors.append(
                            f"Row {row_num}: too many columns (expected {len(cleaned_headers)})."
                        )
                        continue
                    if any(val is None for val in row.values()):
                        row_errors.append(
                            f"Row {row_num}: missing column(s) (expected {len(cleaned_headers)})."
                        )
                        continue

                    field_errs: list[str] = []
                    exp_date: date | None = None
                    category: str | None = None
                    amount: Decimal | None = None
                    description: str | None = None

                    try:
                        exp_date = parse_date(row["date"], field_name="date")
                    except ValidationError as exc:
                        field_errs.append(str(exc))

                    try:
                        category = normalize_category(row["category"])
                    except ValidationError as exc:
                        field_errs.append(str(exc))

                    try:
                        amount = parse_amount(row["amount"], field_name="amount")
                    except ValidationError as exc:
                        field_errs.append(str(exc))

                    try:
                        description = normalize_description(row["description"])
                    except ValidationError as exc:
                        field_errs.append(str(exc))

                    if field_errs:
                        row_errors.append(f"Row {row_num}: {'; '.join(field_errs)}")
                    else:
                        assert (
                            exp_date is not None
                            and category is not None
                            and amount is not None
                            and description is not None
                        )
                        parsed.append((exp_date, category, amount, description))

                if row_errors:
                    details = "\n  - ".join(row_errors)
                    raise ImportErrorData(
                        f"CSV import aborted; no records were saved:\n  - {details}"
                    )

                return parsed
        except csv.Error as exc:
            raise ImportErrorData(
                "CSV import aborted; no records were saved: malformed CSV in "
                f"'{source}' near line {last_line + 1}: {exc}."
            ) from exc
        except UnicodeDecodeError as exc:
            raise ImportErrorData(
                f"CSV file '{source}' is not valid UTF-8: {exc}"
            ) from exc
        except OSError as exc:
            raise ImportErrorData(
                f"Unable to read CSV file '{source}': {exc}"
            ) from exc
