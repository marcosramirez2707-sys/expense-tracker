"""JSON file-backed ExpenseRepository with atomic writes and corruption checks."""

from datetime import date
from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from expense_tracker.domain.errors import StorageError, ValidationError
from expense_tracker.domain.models import Budget, Expense
from expense_tracker.domain.validators import (
    format_money,
    normalize_category,
    normalize_description,
    parse_amount,
    parse_date,
    parse_month,
)


class JsonExpenseRepository:
    """Stores expenses and monthly budgets in a local JSON file."""

    def __init__(self, data_file: Path) -> None:
        self._data_file = Path(data_file)

    @property
    def data_file(self) -> Path:
        return self._data_file

    def _load_state(self) -> tuple[int, list[Expense], dict[str, dict[str, Decimal]]]:
        if not self._data_file.exists():
            return 1, [], {}

        try:
            raw_text = self._data_file.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageError(
                f"Unable to read storage file '{self._data_file}': {exc}"
            ) from exc
        except UnicodeDecodeError as exc:
            raise StorageError(
                f"Storage file '{self._data_file}' is not valid UTF-8: {exc}"
            ) from exc

        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise StorageError(
                f"Corrupted JSON storage file '{self._data_file}': {exc.msg} (line {exc.lineno}, col {exc.colno})."
            ) from exc
        except RecursionError as exc:
            raise StorageError(
                f"Corrupted JSON storage file '{self._data_file}': nesting is too deep to load."
            ) from exc

        if not isinstance(payload, dict):
            raise StorageError(
                f"Corrupted storage file '{self._data_file}': root JSON value must be an object."
            )

        next_id = payload.get("next_id")
        raw_expenses = payload.get("expenses")
        raw_budgets = payload.get("budgets")

        if isinstance(next_id, bool) or not isinstance(next_id, int) or next_id < 1:
            raise StorageError(
                f"Corrupted storage file '{self._data_file}': 'next_id' must be a positive integer."
            )
        if not isinstance(raw_expenses, list):
            raise StorageError(
                f"Corrupted storage file '{self._data_file}': 'expenses' must be a list."
            )
        if not isinstance(raw_budgets, dict):
            raise StorageError(
                f"Corrupted storage file '{self._data_file}': 'budgets' must be an object."
            )

        expenses: list[Expense] = []
        max_id = 0
        for idx, item in enumerate(raw_expenses):
            if not isinstance(item, dict):
                raise StorageError(
                    f"Corrupted storage file '{self._data_file}': expense entry #{idx} must be an object."
                )
            exp_id = item.get("id")
            if isinstance(exp_id, bool) or not isinstance(exp_id, int) or exp_id < 1:
                raise StorageError(
                    f"Corrupted storage file '{self._data_file}': expense entry #{idx} has invalid 'id'."
                )
            try:
                exp_date = parse_date(str(item.get("date", "")), field_name="date")
                category = normalize_category(str(item.get("category", "")))
                amount = parse_amount(str(item.get("amount", "")), field_name="amount")
                description = normalize_description(str(item.get("description", "")))
            except ValidationError as exc:
                raise StorageError(
                    f"Corrupted storage file '{self._data_file}': invalid expense #{exp_id}: {exc}"
                ) from exc

            max_id = max(max_id, exp_id)
            expenses.append(
                Expense(
                    id=exp_id,
                    date=exp_date,
                    category=category,
                    amount=amount,
                    description=description,
                )
            )

        if next_id <= max_id:
            next_id = max_id + 1

        budgets: dict[str, dict[str, Decimal]] = {}
        for month_key, month_map in raw_budgets.items():
            if not isinstance(month_map, dict):
                raise StorageError(
                    f"Corrupted storage file '{self._data_file}': budget entry for '{month_key}' must be an object."
                )
            try:
                month = parse_month(str(month_key), field_name="month")
            except ValidationError as exc:
                raise StorageError(
                    f"Corrupted storage file '{self._data_file}': invalid budget month '{month_key}': {exc}"
                ) from exc

            parsed_cats: dict[str, Decimal] = {}
            for cat_key, amt_raw in month_map.items():
                try:
                    cat = normalize_category(str(cat_key))
                    amt = parse_amount(str(amt_raw), field_name="amount")
                except ValidationError as exc:
                    raise StorageError(
                        f"Corrupted storage file '{self._data_file}': invalid budget for '{month}/{cat_key}': {exc}"
                    ) from exc
                parsed_cats[cat] = amt
            budgets[month] = parsed_cats

        return next_id, expenses, budgets

    def _save_state(
        self,
        next_id: int,
        expenses: list[Expense],
        budgets: dict[str, dict[str, Decimal]],
    ) -> None:
        payload: dict[str, Any] = {
            "next_id": next_id,
            "expenses": [
                {
                    "id": e.id,
                    "date": e.date.isoformat(),
                    "category": e.category,
                    "amount": format_money(e.amount),
                    "description": e.description,
                }
                for e in expenses
            ],
            "budgets": {
                month: {
                    cat: format_money(amt) for cat, amt in sorted(cat_map.items())
                }
                for month, cat_map in sorted(budgets.items())
            },
        }

        try:
            self._data_file.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageError(
                f"Unable to create directory '{self._data_file.parent}': {exc}"
            ) from exc

        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._data_file.parent,
                prefix=".expenses_",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                json.dump(payload, tmp_file, indent=2, ensure_ascii=False)
                tmp_file.write("\n")
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_path, self._data_file)
        except OSError as exc:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            raise StorageError(
                f"Unable to write storage file '{self._data_file}': {exc}"
            ) from exc

    def add_expense(
        self,
        expense_date: date,
        category: str,
        amount: Decimal,
        description: str,
    ) -> Expense:
        next_id, expenses, budgets = self._load_state()
        expense = Expense(
            id=next_id,
            date=expense_date,
            category=category,
            amount=amount,
            description=description,
        )
        expenses.append(expense)
        self._save_state(next_id + 1, expenses, budgets)
        return expense

    def add_expenses_bulk(
        self,
        items: list[tuple[date, str, Decimal, str]],
    ) -> list[Expense]:
        next_id, expenses, budgets = self._load_state()
        created: list[Expense] = []
        for expense_date, category, amount, description in items:
            expense = Expense(
                id=next_id,
                date=expense_date,
                category=category,
                amount=amount,
                description=description,
            )
            next_id += 1
            expenses.append(expense)
            created.append(expense)
        self._save_state(next_id, expenses, budgets)
        return created

    def list_expenses(self) -> list[Expense]:
        _, expenses, _ = self._load_state()
        return expenses

    def set_budget(self, month: str, category: str, amount: Decimal) -> Budget:
        next_id, expenses, budgets = self._load_state()
        budgets.setdefault(month, {})[category] = amount
        self._save_state(next_id, expenses, budgets)
        return Budget(month=month, category=category, amount=amount)

    def get_budgets_for_month(self, month: str) -> dict[str, Decimal]:
        _, _, budgets = self._load_state()
        return dict(budgets.get(month, {}))
