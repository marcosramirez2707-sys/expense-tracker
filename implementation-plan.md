# Implementation Plan — Expense Tracker CLI

## 1. Architecture & Module Responsibilities

The application uses a lightweight 3-layer layout under `src/expense_tracker/` to keep domain logic independent from file I/O and CLI parsing:

```text
src/expense_tracker/
├── __init__.py
├── __main__.py                  # Entry point: python -m expense_tracker
├── domain/
│   ├── __init__.py
│   ├── errors.py                # DomainError, ValidationError, StorageError, ImportErrorData
│   ├── models.py                # Expense, Budget, CategorySummary, MonthlySummary (dataclasses)
│   └── validators.py            # Pure validation & normalization (date, month, Decimal amount, text)
├── application/
│   ├── __init__.py
│   ├── ports.py                 # Protocols: ExpenseRepository, ExpenseSerializer
│   └── service.py               # ExpenseService (use cases: add, list, set_budget, summary, import, export)
└── infrastructure/
    ├── __init__.py
    ├── json_repository.py       # JsonExpenseRepository (atomic write via temp file + replace)
    ├── csv_serializer.py        # CsvExpenseSerializer (strict row validation)
    └── cli.py                   # argparse CLI, formatting, exit codes
tests/
├── conftest.py                  # InMemoryExpenseRepository & shared fixtures
├── test_validators.py
├── test_service.py
├── test_json_repository.py
├── test_csv_serializer.py
└── test_cli_acceptance.py       # End-to-end CLI & acceptance tests
```

### Dependencies
- **Runtime:** Python 3.12+ standard library only (`argparse`, `csv`, `dataclasses`, `datetime`, `decimal`, `json`, `os`, `pathlib`, `sys`, `typing`).
- **Development / Testing:** `pytest` (listed in `requirements-dev.txt`).
- **Dependency direction:** `infrastructure` → `application` → `domain`. `domain` has zero dependencies on `application` or `infrastructure`.

---

## 2. Core Interfaces

```python
class ExpenseRepository(Protocol):
    def add_expense(self, date: date, category: str, amount: Decimal, description: str) -> Expense: ...
    def add_expenses_bulk(self, items: list[tuple[date, str, Decimal, str]]) -> list[Expense]: ...
    def list_expenses(self) -> list[Expense]: ...
    def set_budget(self, month: str, category: str, amount: Decimal) -> Budget: ...
    def get_budgets_for_month(self, month: str) -> dict[str, Decimal]: ...

class ExpenseSerializer(Protocol):
    def export_expenses(self, expenses: list[Expense], output_path: Path) -> int: ...
    def parse_expenses(self, input_path: Path) -> list[tuple[date, str, Decimal, str]]: ...
```

---

## 3. Course Principles — SOLID & Design Patterns

### SOLID Principles Applied

| Principle | Where Applied | Concrete Justification |
|---|---|---|
| **SRP** (Single Responsibility) | `validators.py`, `service.py`, `json_repository.py`, `csv_serializer.py`, `cli.py` | Each module has one reason to change: validation rules, business use cases, JSON persistence format, CSV schema, or CLI presentation. |
| **DIP** (Dependency Inversion) | `ExpenseService` depends on `ExpenseRepository` & `ExpenseSerializer` protocols | Business logic and unit tests do not depend on filesystem JSON or CSV implementations. |
| **OCP** (Open/Closed) | `ExpenseSerializer` protocol | Adding a new export/import format (e.g., JSON export in a future feature branch) adds a new serializer class without modifying `ExpenseService`. |

### Design Patterns Applied (Proportional to Scope)

#### Pattern 1: Repository (`ExpenseRepository` / `JsonExpenseRepository` / `InMemoryExpenseRepository`)
- **Problem:** Business logic (filtering, monthly budget summaries, atomic bulk import) would become tightly coupled to JSON file paths, serialization details, and disk I/O, making unit tests slow and brittle.
- **Participants:**
  - *Interface:* `ExpenseRepository` (`application/ports.py`)
  - *Concrete Repository:* `JsonExpenseRepository` (`infrastructure/json_repository.py`)
  - *Test Double:* `InMemoryExpenseRepository` (`tests/conftest.py`)
  - *Client:* `ExpenseService` (`application/service.py`)
- **Benefit:** Fast, deterministic unit tests in memory; clean isolation of storage error handling (REQ-11) and atomic file writes (REQ-06).
- **Simpler Alternative:** Reading and writing the JSON file directly inside `ExpenseService` with helper functions. That would be ~30 lines shorter, but would couple all service tests to temporary files and mix persistence errors with domain logic.

#### Pattern 2: Strategy (`ExpenseSerializer` / `CsvExpenseSerializer`)
- **Problem:** Importing and exporting tabular data has format-specific parsing, header validation, and error reporting rules that should not bloat `ExpenseService`.
- **Participants:**
  - *Strategy Interface:* `ExpenseSerializer` (`application/ports.py`)
  - *Concrete Strategy:* `CsvExpenseSerializer` (`infrastructure/csv_serializer.py`)
  - *Context:* `ExpenseService` (`application/service.py`)
- **Benefit:** Keeps CSV validation isolated (REQ-07, REQ-08) and allows adding another format (e.g., JSON summary export in a later GitFlow branch) cleanly.
- **Simpler Alternative:** Two standalone functions `read_csv()` and `write_csv()` imported directly by `ExpenseService`. Acceptable if only CSV will ever exist, though slightly harder to swap or mock.

#### Patterns Intentionally Omitted (Avoiding Over-Engineering)
- **Abstract Factory / Builder / Observer / Command:** Unnecessary for a single-user CLI with 5 commands and 1 storage backend. Introducing them would add boilerplate without solving a real problem.

---

## 4. Ordered Implementation Steps

| Step | GitFlow Branch | Scope & Deliverables | Linked Requirements | Verification Checks |
|---|---|---|---|---|
| **1** | `feature/core-domain` | Create package skeleton (`pyproject.toml`, `requirements-dev.txt`), `domain/errors.py`, `domain/models.py`, `domain/validators.py`, and `tests/test_validators.py`. | REQ-01, REQ-02, REQ-09, REQ-10 | `pytest -v tests/test_validators.py` passes all valid/invalid date, month, `Decimal` amount, and category cases. |
| **2** | `feature/core-domain` | Implement `application/ports.py`, `application/service.py`, `tests/conftest.py` (`InMemoryExpenseRepository`), and `tests/test_service.py` (add, filter, sort, budget, monthly summary). | REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-10 | `pytest -v tests/test_service.py` passes, including negative remaining budget and combined filters. |
| **3** | `feature/persistence-and-cli` | Implement `infrastructure/json_repository.py` (atomic save, directory creation, corrupted JSON detection) and `tests/test_json_repository.py`. | REQ-06, REQ-10, REQ-11 | `pytest -v tests/test_json_repository.py` confirms reload persistence, Decimal string round-trip, and corrupted file rejection. |
| **4** | `feature/persistence-and-cli` | Implement `infrastructure/cli.py` and `__main__.py` supporting `add`, `list`, `set-budget`, `summary`, plus `--data-file` / `EXPENSE_DATA_PATH` resolution and clean error handling. | REQ-01..06, REQ-09 | `pytest -v tests/test_cli_acceptance.py` passes AC-01..AC-04; manual CLI run verifies exit codes and `stderr`. |
| **5** | `feature/csv-io-and-docker` | Implement `infrastructure/csv_serializer.py`, wire `export`/`import` in `ExpenseService` and `cli.py`, and add `tests/test_csv_serializer.py` + AC-05/AC-06 acceptance tests. | REQ-07, REQ-08, REQ-09 | `pytest -v` passes all tests; verify atomic rollback on malformed CSV (AC-06). |
| **6** | `feature/csv-io-and-docker` | Create `Dockerfile`, `.dockerignore`, and `README.md` with exact build, run, test, and persistence volume commands. | REQ-12 | Build Docker image, run `pytest -v` in container, run AC-01..AC-07 in container, and verify volume persistence across container replacement. |
| **7** | `release/v1.0.0` | Merge `develop` → `release/v1.0.0`, run full verification checklist, merge to `main` and tag `v1.0.0`, merge back to `develop`. | All (`REQ-01..12`) | Clean `git log --graph`, all acceptance examples verified and archived in `evidence/`. |
| **8** | `feature/budget-alerts` *(post-release change)* | Add `summary --warn-threshold <pct>` with a `STATUS` column (`OK` / `WARNING` / `EXCEEDED` / `-`) in `validators.py`, `models.py`, `service.py` and `cli.py`; add tests; release `v1.1.0`. | REQ-13 (documented in `requirements.md` in `v1.1.1`) | `pytest -v` in Docker + manual CLI check (AC-08) + diff recorded in `evidence/05-findings-and-diffs.md`. |
| **9** | `hotfix/1.1.1` *(from `main`, released defects)* | Write regression tests first and confirm they fail on `v1.1.0`. Then: cap amounts at `999999999.99` before `quantize()` (`validators.py`); parse CSV with `strict=True`, turn `csv.Error` into `ImportErrorData` and report file line numbers (`csv_serializer.py`); turn `RecursionError` into `StorageError` (`json_repository.py`); update README, Dockerfile, requirements and evidence. Merge into `main`, tag `v1.1.1`, merge into `develop`. | REQ-01, REQ-04, REQ-08, REQ-09, REQ-11, REQ-12 | `pytest -v` locally and in Docker; AC-07, AC-09 and AC-10 checked by hand; findings in `evidence/07-independent-review-hotfix.md`. |
