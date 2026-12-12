# Requirements Specification — Expense Tracker CLI

## 1. Overview & Intended User

- **Application:** Expense Tracker (CLI)
- **Intended User:** An individual student or professional who wants a lightweight, offline, scriptable command-line tool to track personal expenses, set monthly category budgets, review remaining budget, and exchange records via CSV.
- **Interface:** Command-Line Interface (`python -m expense_tracker <command> [options]`)
- **Language & Runtime:** Python 3.12+ (standard library only for runtime; zero third-party runtime dependencies)
- **Actual Test Command:** `pytest -v` (inside `.venv` locally or inside the Docker image)

---

## 2. Functional & Non-Functional Requirements

| ID | Requirement |
|---|---|
| **REQ-01** | **Add expense:** Record an expense with `date` (`YYYY-MM-DD`), `category`, `amount` (positive decimal with up to 2 decimal places, maximum `999999999.99`), and `description` (non-empty string). Assign a unique sequential integer `id` automatically. |
| **REQ-02** | **Category normalization:** Trim surrounding whitespace from categories and normalize to lowercase so `"Food"`, `" food "`, and `"FOOD"` map to the same category (`"food"`). |
| **REQ-03** | **Filter and list expenses:** List stored expenses sorted by `date` ascending (tie-broken by `id` ascending). Support optional filters: `--category <name>`, `--month <YYYY-MM>`, `--from <YYYY-MM-DD>`, and `--to <YYYY-MM-DD>`. Filters may be combined. |
| **REQ-04** | **Set monthly budget:** Set or update a monthly budget for a given `month` (`YYYY-MM`) and `category` with a positive decimal `amount` (up to 2 decimal places, maximum `999999999.99`). Setting a budget for an existing `(month, category)` pair replaces the previous value. |
| **REQ-05** | **Show totals and remaining budget:** Provide a `summary --month <YYYY-MM>` command that displays, for each category with expenses or a budget in that month: total spent, monthly budget (or `N/A` if unset), and remaining budget (`budget - spent`, negative if exceeded), plus the overall monthly total spent. |
| **REQ-06** | **Local persistence:** Persist expenses and budgets in a local JSON file. The storage path must be configurable via `--data-file <path>` (highest priority), `EXPENSE_DATA_PATH` environment variable, or default `./data/expenses.json`. Create parent directories automatically if missing. |
| **REQ-07** | **CSV export:** Export expenses to a CSV file (`export --output <path>`) with header `id,date,category,amount,description`. Support the same optional filters as `list` (`--category`, `--month`, `--from`, `--to`). |
| **REQ-08** | **CSV import (atomic):** Import expenses from a CSV file (`import --input <path>`) with required columns `date,category,amount,description` (any `id` column is ignored and new IDs are assigned). Validate every row before saving: if **any** row is invalid, the header is malformed, or the CSV syntax is malformed (e.g., an unclosed quote), reject the entire import without modifying stored data and report the exact failing row number(s) as file line numbers (header = line 1). |
| **REQ-09** | **Input validation & CLI error handling:** Reject invalid inputs with a clear, human-readable message on `stderr` and a non-zero exit code (`1` for domain/validation/IO errors, `2` for CLI argument errors). Never expose raw Python tracebacks for expected user errors. |
| **REQ-10** | **Monetary precision:** Represent and compute all monetary values with `decimal.Decimal` (never binary `float`), formatting outputs consistently to 2 decimal places (e.g., `12.50`). |
| **REQ-11** | **Corrupted storage handling:** If the JSON data file is malformed or unreadable, fail cleanly with a descriptive error on `stderr` and exit code `1` without overwriting the corrupted file. |
| **REQ-12** | **Docker packaging:** Provide a `Dockerfile` (`python:3.12-slim`) and exact `README.md` commands to build the image, run CLI commands with a mounted volume for persistence, and run `pytest -v` inside the container. |
| **REQ-13** | **Budget alert threshold** *(v1.1.0 change)*: `summary --month <YYYY-MM> --warn-threshold <pct>` accepts a percentage from `0.01` to `100` (up to 2 decimal places) and adds a `STATUS` column per category: `EXCEEDED` if spent > budget, `WARNING` if spent >= `pct`% of the budget, `OK` otherwise, and `-` if the category has no budget. Without the flag, the 4-column output of REQ-05 is unchanged. |

---

## 3. Valid and Invalid Inputs

| Field / Input | Valid Examples | Invalid Examples (must be rejected) |
|---|---|---|
| `date` | `2026-03-15`, `2024-02-29` (leap year) | `2026-02-30`, `15-03-2026`, `2026/03/15`, `""`, `not-a-date` |
| `month` | `2026-03`, `2026-12` | `2026-13`, `2026-00`, `2026-3`, `03-2026`, `""` |
| `amount` | `0.01`, `15`, `42.5`, `1200.99`, `999999999.99` | `0`, `-5.00`, `12.345` (>2 decimals), `NaN`, `inf`, `abc`, `""`, `1000000000` (> maximum), `99999999999999999999999999999` |
| `--warn-threshold` | `80`, `99.5`, `100`, `0.01` | `0`, `-10`, `100.01`, `150`, `abc`, `""` |
| `category` | `food`, `  Transport `, `rent-home` | `""`, `"   "` (whitespace only) |
| `description` | `Lunch at campus`, `Monthly bus pass` | `""`, `"   "` (whitespace only) |
| Date range (`--from` / `--to`) | `--from 2026-03-01 --to 2026-03-31` | `--from 2026-03-31 --to 2026-03-01` (`from > to`) |
| CSV file (`import`) | UTF-8 CSV with header `date,category,amount,description` and valid rows (quoted fields, including quoted line breaks, are allowed) | Missing file, empty file, missing required column, row with negative amount or bad date, extra/missing columns, malformed CSV syntax (unclosed quote, text after a closing quote) |
| JSON storage file | Valid JSON matching schema or non-existent file (starts empty) | Truncated/invalid JSON, wrong root type (e.g., JSON list instead of object) |

---

## 4. Acceptance Examples

All commands below assume `EXPENSE_DATA_PATH=/tmp/test_expenses.json` (or `--data-file`).

### AC-01 — Add expenses and list them (REQ-01, REQ-02, REQ-03, REQ-06, REQ-10)
```bash
python -m expense_tracker add --date 2026-03-10 --category " Food " --amount 12.50 --description "Campus lunch"
python -m expense_tracker add --date 2026-03-05 --category transport --amount 20 --description "Bus card"
python -m expense_tracker list
```
- **Expected:** Exit code `0` for all commands. `list` prints expense `#2` (`2026-03-05`, `transport`, `20.00`) before `#1` (`2026-03-10`, `food`, `12.50`).

### AC-02 — Set budgets and view monthly summary (REQ-04, REQ-05, REQ-10)
```bash
python -m expense_tracker set-budget --month 2026-03 --category food --amount 100.00
python -m expense_tracker set-budget --month 2026-03 --category transport --amount 15.00
python -m expense_tracker summary --month 2026-03
```
- **Expected:** Exit code `0`. Output shows:
  - `food`: spent `12.50`, budget `100.00`, remaining `87.50`
  - `transport`: spent `20.00`, budget `15.00`, remaining `-5.00`
  - Total spent: `32.50`

### AC-03 — Reject invalid expense input (REQ-01, REQ-09)
```bash
python -m expense_tracker add --date 2026-02-30 --category food --amount -10 --description "Bad"
```
- **Expected:** Exit code `1`, clear error message on `stderr`, no record written to storage.

### AC-04 — Filter expenses by category and date range (REQ-03)
```bash
python -m expense_tracker list --category FOOD --from 2026-03-08 --to 2026-03-15
```
- **Expected:** Exit code `0`. Only `"Campus lunch"` (`2026-03-10`, `food`, `12.50`) is shown.

### AC-05 — Export and import valid CSV (REQ-07, REQ-08)
```bash
python -m expense_tracker export --output /tmp/out.csv
python -m expense_tracker --data-file /tmp/other.json import --input /tmp/out.csv
python -m expense_tracker --data-file /tmp/other.json list
```
- **Expected:** Exit code `0`. `/tmp/out.csv` contains header `id,date,category,amount,description` and 2 rows. `/tmp/other.json` now contains both imported expenses.

### AC-06 — Reject malformed CSV atomically (REQ-08, REQ-09)
Given `bad.csv`:
```csv
date,category,amount,description
2026-03-12,food,9.50,Valid row
2026-03-99,food,-3.00,Invalid row
```
```bash
python -m expense_tracker import --input bad.csv
```
- **Expected:** Exit code `1`, error on `stderr` referencing row 3 (or data row 2), and **neither** row is saved to storage.

### AC-07 — Persistence across Docker container replacement (REQ-06, REQ-12)
```bash
docker run --rm -v expense_data:/data expense-tracker add --date 2026-03-10 --category food --amount 12.50 --description "Docker test"
docker run --rm -v expense_data:/data expense-tracker list
```
- **Expected:** Second container (new container instance) prints the `"Docker test"` expense created by the first container.

### AC-08 — Budget alert threshold (REQ-13) *(v1.1.0)*
Given AC-01 and AC-02 data, plus:
```bash
python -m expense_tracker add --date 2026-03-20 --category food --amount 72.50 --description "Groceries"
python -m expense_tracker summary --month 2026-03 --warn-threshold 80
```
- **Expected:** Exit code `0`. Output has a `STATUS` column: `food` (spent `85.00` of `100.00`) is `WARNING`; `transport` (spent `20.00` of `15.00`) is `EXCEEDED`. `--warn-threshold 150` fails with exit code `1`.

### AC-09 — Reject an amount above the maximum without a traceback (REQ-01, REQ-09) *(v1.1.1)*
```bash
python -m expense_tracker add --date 2026-03-10 --category food --amount 99999999999999999999999999999 --description "Typo"
```
- **Expected:** Exit code `1`, `stderr` says the amount must not exceed `999999999.99`, no Python traceback, no record written.

### AC-10 — Reject malformed CSV syntax atomically (REQ-08, REQ-09) *(v1.1.1)*
Given `unclosed.csv` (the quote opened on line 2 is never closed):
```csv
date,category,amount,description
2026-03-01,food,1.00,"Lunch
2026-03-02,food,2.00,Dinner
```
```bash
python -m expense_tracker import --input unclosed.csv
```
- **Expected:** Exit code `1`, `stderr` reports malformed CSV near line 2, and no rows are saved.

---

## 5. Persistence Format

JSON file structure:
```json
{
  "next_id": 3,
  "expenses": [
    {
      "id": 1,
      "date": "2026-03-10",
      "category": "food",
      "amount": "12.50",
      "description": "Campus lunch"
    }
  ],
  "budgets": {
    "2026-03": {
      "food": "100.00"
    }
  }
}
```
Amounts are stored as strings in JSON to preserve exact `Decimal` representation without floating-point rounding.

---

## 6. Scope Exclusions

Out of scope for release `v1.0.0`:
- Web UI, desktop GUI, or interactive TUI menu.
- Multi-currency support or exchange-rate conversion.
- User accounts, authentication, or cloud sync.
- Editing or deleting individual expenses (unless added as a later change).
- Recurring/scheduled expenses or external SQL database servers.

---

## 7. Revision History

| Version | Change |
|---|---|
| `v1.0.0` | Initial specification: REQ-01 to REQ-12, AC-01 to AC-07. |
| `v1.1.0` | Post-release change `feature/budget-alerts`: `summary --warn-threshold`. It was released without updating this file; REQ-13 and AC-08 were documented retroactively in `v1.1.1`. |
| `v1.1.1` | Hotfix after independent review (`evidence/07-independent-review-hotfix.md`): maximum amount `999999999.99` (REQ-01, REQ-04), malformed CSV syntax rejected and errors reported by file line number (REQ-08), AC-09 and AC-10 added. |
