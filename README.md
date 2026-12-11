# Expense Tracker CLI

A lightweight, offline, scriptable command-line tool to record personal expenses, configure monthly category budgets, review remaining budget, and import/export records via CSV.

- **Runtime:** Python 3.12+ standard library only (zero third-party runtime dependencies).
- **Monetary Precision:** All amounts are validated and computed with `decimal.Decimal` and stored as strings in JSON.
- **Persistence:** Atomic JSON writes with automatic parent directory creation and corrupted-file detection.

---

## Local Setup & Usage

```bash
# Activate virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# Install package in editable mode (optional, or set PYTHONPATH=src)
pip install -r requirements-dev.txt
```

Run commands with `PYTHONPATH=src` (or after editable install):

```bash
# Add expenses
python -m expense_tracker add --date 2026-03-10 --category " Food " --amount 12.50 --description "Campus lunch"
python -m expense_tracker add --date 2026-03-05 --category transport --amount 20 --description "Bus card"

# List and filter expenses
python -m expense_tracker list
python -m expense_tracker list --category FOOD --from 2026-03-08 --to 2026-03-15
python -m expense_tracker list --month 2026-03

# Set monthly budgets and inspect summary (optional --warn-threshold alerts)
python -m expense_tracker set-budget --month 2026-03 --category food --amount 100.00
python -m expense_tracker set-budget --month 2026-03 --category transport --amount 15.00
python -m expense_tracker summary --month 2026-03
python -m expense_tracker summary --month 2026-03 --warn-threshold 80

# Export and import CSV (atomic validation on import)
python -m expense_tracker export --output ./out.csv
python -m expense_tracker --data-file ./other.json import --input ./out.csv
```

### Storage Path Resolution
1. `--data-file <path>` (highest priority; accepted before or after the subcommand)
2. `EXPENSE_DATA_PATH` environment variable
3. Default: `./data/expenses.json` (in Docker: `/data/expenses.json`)

### Local Tests
```bash
pytest -v
```

---

## Docker Usage

### 1. Build the Image
```bash
docker build -t expense-tracker .
```

### 2. Run CLI Commands with Persistent Volume
```bash
docker run --rm -v expense_data:/data expense-tracker add --date 2026-03-10 --category food --amount 12.50 --description "Docker test"
docker run --rm -v expense_data:/data expense-tracker list
docker run --rm -v expense_data:/data expense-tracker set-budget --month 2026-03 --category food --amount 100.00
docker run --rm -v expense_data:/data expense-tracker summary --month 2026-03
```

Because `EXPENSE_DATA_PATH=/data/expenses.json` is set inside the image, mounting `-v expense_data:/data` persists data across container replacements.

### 3. Run the Test Suite Inside Docker
```bash
docker run --rm --entrypoint pytest expense-tracker -v
```

---

## Exit Codes
- `0`: Success
- `1`: Validation, storage, CSV import, or I/O error (clean message on `stderr`, no traceback)
- `2`: Invalid CLI arguments
