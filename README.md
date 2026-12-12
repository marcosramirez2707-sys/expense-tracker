# Expense Tracker CLI

A lightweight, offline, scriptable command-line tool to record personal expenses, configure monthly category budgets, review remaining budget, and import/export records via CSV.

- **Runtime:** Python 3.12+ standard library only (zero third-party runtime dependencies).
- **Monetary Precision:** All amounts are validated and computed with `decimal.Decimal` and stored as strings in JSON.
- **Persistence:** Atomic JSON writes with automatic parent directory creation and corrupted-file detection.
- **Version:** 1.1.1 (see `requirements.md`, section 7, for the revision history).

---

## Local Setup

Run these commands from the project folder.

Windows (PowerShell):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pip install -e .
```

macOS / Linux:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pip install -e .
```

`pip install -e .` installs the package from `src/`, so `python -m expense_tracker` (and the `expense-tracker` command) work from any folder. Without it, `python -m expense_tracker` fails with `No module named expense_tracker`.

## Usage

```bash
# Add expenses
python -m expense_tracker add --date 2026-03-10 --category " Food " --amount 12.50 --description "Campus lunch"
python -m expense_tracker add --date 2026-03-05 --category transport --amount 20 --description "Bus card"

# List and filter expenses
python -m expense_tracker list
python -m expense_tracker list --category FOOD --from 2026-03-08 --to 2026-03-15
python -m expense_tracker list --month 2026-03

# Set monthly budgets and inspect summary (optional --warn-threshold alerts, REQ-13)
python -m expense_tracker set-budget --month 2026-03 --category food --amount 100.00
python -m expense_tracker set-budget --month 2026-03 --category transport --amount 15.00
python -m expense_tracker summary --month 2026-03
python -m expense_tracker summary --month 2026-03 --warn-threshold 80

# Export and import CSV (atomic validation on import)
python -m expense_tracker export --output ./out.csv
python -m expense_tracker --data-file ./other.json import --input ./out.csv
```

### Input Rules
- `date`: `YYYY-MM-DD` (real calendar date). `month`: `YYYY-MM`.
- `amount` (expenses and budgets): from `0.01` to `999999999.99`, at most 2 decimal places.
- `--warn-threshold`: percentage from `0.01` to `100`.
- CSV import: header `date,category,amount,description` (an `id` column is ignored). The whole file is rejected if any row is invalid or the CSV syntax is malformed (for example, an unclosed quote); errors report the file line number (header = line 1).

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

### 2. Show the Help (default `CMD`)
```bash
docker run --rm expense-tracker
```

### 3. Run CLI Commands with a Persistent Volume
```bash
docker run --rm -v expense_data:/data expense-tracker add --date 2026-03-10 --category food --amount 12.50 --description "Docker test"
docker run --rm -v expense_data:/data expense-tracker list
docker run --rm -v expense_data:/data expense-tracker set-budget --month 2026-03 --category food --amount 100.00
docker run --rm -v expense_data:/data expense-tracker summary --month 2026-03 --warn-threshold 80
```

`--rm` deletes each container when it stops, so every command above runs in a new container. The expense added by the first container is listed by the second one because `EXPENSE_DATA_PATH=/data/expenses.json` is set inside the image and the named volume `expense_data` keeps `/data` (AC-07). Inspect the volume with `docker volume inspect expense_data`.

### 4. Import and Export CSV Files from Your Folder
Mount the current folder at `/work` so the container can read and write your CSV files.

Windows (PowerShell):
```powershell
docker run --rm -v expense_data:/data -v "${PWD}:/work" expense-tracker export --output /work/out.csv
docker run --rm -v expense_data:/data -v "${PWD}:/work" expense-tracker import --input /work/out.csv
```

macOS / Linux:
```bash
docker run --rm -v expense_data:/data -v "$(pwd):/work" expense-tracker export --output /work/out.csv
docker run --rm -v expense_data:/data -v "$(pwd):/work" expense-tracker import --input /work/out.csv
```

### 5. Run the Test Suite Inside Docker
```bash
docker run --rm --entrypoint pytest expense-tracker -v
```

### 6. Start Again from Empty Storage
```bash
docker volume rm expense_data
```

### How the Dockerfile Uses the Course Instructions
| Instruction | What it does here |
|---|---|
| `FROM python:3.12-slim` | Starting image with Python 3.12. |
| `LABEL description=...` | Describes the image. |
| `ENV` | Sets `EXPENSE_DATA_PATH=/data/expenses.json` and the Python path. |
| `WORKDIR /app` | Working folder inside the image. |
| `COPY` | Adds `requirements-dev.txt`, `src/` and `tests/`. |
| `RUN` | Runs during the build: installs pytest and creates `/data`. |
| `VOLUME ["/data"]` | Marks `/data` as persistent storage. |
| `ENTRYPOINT` + `CMD` | Runs when the container starts: `python -m expense_tracker`, with `--help` as default arguments. |
| `EXPOSE` | Not used: the CLI is not a server and listens on no port. |

---

## Exit Codes
- `0`: Success
- `1`: Validation, storage, CSV import, or I/O error (clean message on `stderr`, no traceback)
- `2`: Invalid CLI arguments
