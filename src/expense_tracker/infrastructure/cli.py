"""Command-line interface for Expense Tracker."""

import argparse
import os
from pathlib import Path
import sys
from typing import Sequence

from expense_tracker.application.service import ExpenseService
from expense_tracker.domain.errors import DomainError
from expense_tracker.domain.models import Expense, MonthlySummary
from expense_tracker.domain.validators import format_money
from expense_tracker.infrastructure.csv_serializer import CsvExpenseSerializer
from expense_tracker.infrastructure.json_repository import JsonExpenseRepository

DEFAULT_DATA_FILE = Path("./data/expenses.json")
ENV_DATA_PATH = "EXPENSE_DATA_PATH"


def resolve_data_file(cli_data_file: str | None) -> Path:
    """Resolve storage path: --data-file > EXPENSE_DATA_PATH > ./data/expenses.json."""
    if cli_data_file:
        return Path(cli_data_file)
    env_path = os.environ.get(ENV_DATA_PATH, "").strip()
    if env_path:
        return Path(env_path)
    return DEFAULT_DATA_FILE


def _add_data_file_arg(parser: argparse.ArgumentParser, *, dest: str) -> None:
    parser.add_argument(
        "--data-file",
        dest=dest,
        default=None,
        help="Path to the JSON storage file (overrides EXPENSE_DATA_PATH).",
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the argparse parser for all Expense Tracker commands."""
    parser = argparse.ArgumentParser(
        prog="expense_tracker",
        description="Track personal expenses, set monthly budgets, and exchange CSV records.",
    )
    _add_data_file_arg(parser, dest="global_data_file")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # add
    add_parser = subparsers.add_parser("add", help="Record a new expense.")
    _add_data_file_arg(add_parser, dest="sub_data_file")
    add_parser.add_argument("--date", required=True, help="Expense date (YYYY-MM-DD).")
    add_parser.add_argument("--category", required=True, help="Expense category.")
    add_parser.add_argument(
        "--amount", required=True, help="Positive amount with up to 2 decimal places."
    )
    add_parser.add_argument(
        "--description", required=True, help="Short expense description."
    )

    # list
    list_parser = subparsers.add_parser("list", help="List expenses with optional filters.")
    _add_data_file_arg(list_parser, dest="sub_data_file")
    list_parser.add_argument("--category", default=None, help="Filter by category.")
    list_parser.add_argument("--month", default=None, help="Filter by month (YYYY-MM).")
    list_parser.add_argument(
        "--from", dest="date_from", default=None, help="Start date inclusive (YYYY-MM-DD)."
    )
    list_parser.add_argument(
        "--to", dest="date_to", default=None, help="End date inclusive (YYYY-MM-DD)."
    )

    # set-budget
    budget_parser = subparsers.add_parser(
        "set-budget", help="Set or update a monthly budget for a category."
    )
    _add_data_file_arg(budget_parser, dest="sub_data_file")
    budget_parser.add_argument("--month", required=True, help="Target month (YYYY-MM).")
    budget_parser.add_argument("--category", required=True, help="Target category.")
    budget_parser.add_argument(
        "--amount", required=True, help="Positive budget amount (up to 2 decimals)."
    )

    # summary
    summary_parser = subparsers.add_parser(
        "summary", help="Show monthly spending totals and remaining budgets."
    )
    _add_data_file_arg(summary_parser, dest="sub_data_file")
    summary_parser.add_argument("--month", required=True, help="Target month (YYYY-MM).")
    summary_parser.add_argument(
        "--warn-threshold",
        dest="warn_threshold",
        default=None,
        help="Flag categories at or above this percentage of budget (0.01-100).",
    )

    # export
    export_parser = subparsers.add_parser(
        "export", help="Export expenses to a CSV file with optional filters."
    )
    _add_data_file_arg(export_parser, dest="sub_data_file")
    export_parser.add_argument("--output", required=True, help="Destination CSV file path.")
    export_parser.add_argument("--category", default=None, help="Filter by category.")
    export_parser.add_argument("--month", default=None, help="Filter by month (YYYY-MM).")
    export_parser.add_argument(
        "--from", dest="date_from", default=None, help="Start date inclusive (YYYY-MM-DD)."
    )
    export_parser.add_argument(
        "--to", dest="date_to", default=None, help="End date inclusive (YYYY-MM-DD)."
    )

    # import
    import_parser = subparsers.add_parser(
        "import", help="Atomically import expenses from a CSV file."
    )
    _add_data_file_arg(import_parser, dest="sub_data_file")
    import_parser.add_argument("--input", required=True, help="Source CSV file path.")

    return parser


def _format_expenses_table(expenses: list[Expense]) -> str:
    if not expenses:
        return "No expenses found."

    rows = [
        (
            str(e.id),
            e.date.isoformat(),
            e.category,
            format_money(e.amount),
            e.description,
        )
        for e in expenses
    ]
    headers = ("ID", "DATE", "CATEGORY", "AMOUNT", "DESCRIPTION")
    widths = [
        max(len(headers[i]), *(len(r[i]) for r in rows)) for i in range(len(headers))
    ]

    def fmt_row(cols: tuple[str, ...]) -> str:
        return (
            f"{cols[0]:>{widths[0]}}  "
            f"{cols[1]:<{widths[1]}}  "
            f"{cols[2]:<{widths[2]}}  "
            f"{cols[3]:>{widths[3]}}  "
            f"{cols[4]}"
        )

    lines = [
        fmt_row(headers),
        "  ".join("-" * w for w in widths),
    ]
    lines.extend(fmt_row(r) for r in rows)
    return "\n".join(lines)


def _format_summary(summary: MonthlySummary) -> str:
    lines = [f"Monthly Summary: {summary.month}"]
    if not summary.categories:
        lines.append("No expenses or budgets recorded for this month.")
        lines.append(f"Total spent: {format_money(summary.total_spent)}")
        return "\n".join(lines)

    show_status = summary.warn_threshold is not None
    if show_status:
        rows = [
            (
                c.category,
                format_money(c.spent),
                format_money(c.budget) if c.budget is not None else "N/A",
                format_money(c.remaining) if c.remaining is not None else "N/A",
                c.status or "-",
            )
            for c in summary.categories
        ]
        headers: tuple[str, ...] = ("CATEGORY", "SPENT", "BUDGET", "REMAINING", "STATUS")
    else:
        rows = [
            (
                c.category,
                format_money(c.spent),
                format_money(c.budget) if c.budget is not None else "N/A",
                format_money(c.remaining) if c.remaining is not None else "N/A",
            )
            for c in summary.categories
        ]
        headers = ("CATEGORY", "SPENT", "BUDGET", "REMAINING")

    widths = [
        max(len(headers[i]), *(len(r[i]) for r in rows)) for i in range(len(headers))
    ]

    def fmt_row(cols: tuple[str, ...]) -> str:
        base = (
            f"{cols[0]:<{widths[0]}}  "
            f"{cols[1]:>{widths[1]}}  "
            f"{cols[2]:>{widths[2]}}  "
            f"{cols[3]:>{widths[3]}}"
        )
        if show_status:
            return f"{base}  {cols[4]:<{widths[4]}}"
        return base

    lines.append(fmt_row(headers))
    lines.append("  ".join("-" * w for w in widths))
    lines.extend(fmt_row(r) for r in rows)
    lines.append(f"Total spent: {format_money(summary.total_spent)}")
    return "\n".join(lines)


def run_cli(argv: Sequence[str] | None = None) -> int:
    """Execute the CLI and return a POSIX exit code."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1

    chosen_data_file = args.sub_data_file or args.global_data_file
    data_path = resolve_data_file(chosen_data_file)
    repo = JsonExpenseRepository(data_path)
    serializer = CsvExpenseSerializer()
    service = ExpenseService(repository=repo, serializer=serializer)

    try:
        if args.command == "add":
            exp = service.add_expense(
                date_raw=args.date,
                category_raw=args.category,
                amount_raw=args.amount,
                description_raw=args.description,
            )
            print(
                f"Added expense #{exp.id}: {exp.date.isoformat()} | {exp.category} | "
                f"{format_money(exp.amount)} | {exp.description}"
            )
            return 0

        if args.command == "list":
            expenses = service.list_expenses(
                category_raw=args.category,
                month_raw=args.month,
                date_from_raw=args.date_from,
                date_to_raw=args.date_to,
            )
            print(_format_expenses_table(expenses))
            return 0

        if args.command == "set-budget":
            budget = service.set_budget(
                month_raw=args.month,
                category_raw=args.category,
                amount_raw=args.amount,
            )
            print(
                f"Set budget for {budget.month} / {budget.category}: {format_money(budget.amount)}"
            )
            return 0

        if args.command == "summary":
            summary = service.monthly_summary(
                month_raw=args.month,
                warn_threshold_raw=args.warn_threshold,
            )
            print(_format_summary(summary))
            return 0

        if args.command == "export":
            count = service.export_expenses(
                output_path=Path(args.output),
                category_raw=args.category,
                month_raw=args.month,
                date_from_raw=args.date_from,
                date_to_raw=args.date_to,
            )
            print(f"Exported {count} expense(s) to {args.output}")
            return 0

        if args.command == "import":
            imported = service.import_expenses(input_path=Path(args.input))
            print(f"Imported {len(imported)} expense(s) from {args.input}")
            return 0

        print(f"Error: unknown command '{args.command}'.", file=sys.stderr)
        return 2
    except DomainError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def main() -> None:
    """Console script entry point."""
    raise SystemExit(run_cli())
