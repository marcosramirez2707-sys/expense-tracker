# 01 — Initial Ambiguity & Edge-Case Review

**Date:** 2026-12-11  
**Reviewed Artifacts:** `requirements.md`, `implementation-plan.md`  
**Purpose:** Identify underspecified behaviors, edge cases, and integration traps before writing application code so implementation decisions are explicit and testable.

---

## Findings & Explicit Design Decisions

### 1. Docker Default Data Path (REQ-06, REQ-12, AC-07)
- **Ambiguity:** `REQ-06` specifies a default storage path of `./data/expenses.json`, whereas `AC-07` mounts a Docker volume at `/data` (`-v expense_data:/data`) without passing `--data-file` or `-e EXPENSE_DATA_PATH`.
- **Decision:** Set `ENV EXPENSE_DATA_PATH=/data/expenses.json` in the `Dockerfile` and set `ENTRYPOINT ["python", "-m", "expense_tracker"]`. Local runs still default to `./data/expenses.json`, while Docker runs automatically persist inside `/data/expenses.json` when `/data` is mounted.

### 2. Position of `--data-file` Flag on CLI (REQ-06, AC-05)
- **Ambiguity:** `AC-05` places `--data-file` *before* the subcommand (`python -m expense_tracker --data-file /tmp/other.json import ...`), while users commonly place global flags *after* the subcommand (`import --data-file ...`).
- **Decision:** Accept `--data-file` both before and after the subcommand. If provided in either position, it takes precedence over `EXPENSE_DATA_PATH` and the default path.

### 3. Combining `--month` with `--from` / `--to` Filters (REQ-03, REQ-07)
- **Ambiguity:** `REQ-03` states filters may be combined, without specifying how `--month` interacts with `--from` / `--to`.
- **Decision:** Treat all supplied filters as a logical **AND** (intersection). `--from` and `--to` are inclusive bounds (`from_date <= expense.date <= to_date`). If both `--from` and `--to` are provided and `from_date > to_date`, fail with `ValidationError` (exit code `1`).

### 4. Monthly Summary Categories with Zero Spend or No Budget (REQ-05)
- **Ambiguity:** Formatting when a category has a budget but no expenses, or expenses without a budget.
- **Decision:**
  - Include every category that has at least one expense **or** a budget in the requested month, sorted alphabetically by category name.
  - Budgeted with zero spend: `spent = 0.00`, `budget = <amount>`, `remaining = <amount>`.
  - Unbudgeted with spend: `spent = <amount>`, `budget = N/A`, `remaining = N/A`.
  - Always print the overall monthly `Total spent: <amount>` (even if `0.00`).

### 5. Strict Monetary Parsing & Precision (REQ-01, REQ-04, REQ-10)
- **Ambiguity:** Python's `Decimal()` accepts scientific notation (`1e2`), leading signs (`+10`), underscores (`1_000`), and trailing zeros beyond 2 decimals (`12.500`), whereas `REQ-01` requires a positive decimal with up to 2 decimal places.
- **Decision:** Validate trimmed input strings against a strict pattern (`^\d+(?:\.\d{1,2})?$`) before converting to `Decimal`, verify `amount > Decimal("0")`, and quantize stored/displayed values to `Decimal("0.01")`.

### 6. CSV Import Validation & Line Number Reporting (REQ-08, AC-06)
- **Ambiguity:** Handling UTF-8 BOM, extra/missing columns, blank lines, and whether row errors report 1-based CSV file line numbers or 1-based data row numbers.
- **Decision:**
  - Open CSV files with `encoding="utf-8-sig"` and `newline=""`.
  - Reject missing files, unreadable files, and empty files (no header).
  - Required headers: `date`, `category`, `amount`, `description`; optional `id` column is allowed and ignored; any unknown extra header column is rejected.
  - Reject rows with missing columns (`None` values) or extra columns (`None` key in `csv.DictReader`).
  - Validate **all** rows before persisting anything. Collect all failing rows and report 1-based CSV file line numbers (e.g., `Row 3: ...`, where header is Row 1), matching `AC-06`.

### 7. Corrupted Storage Detection (REQ-11)
- **Ambiguity:** "Malformed or unreadable" could mean invalid JSON syntax only, or also structurally invalid JSON (e.g., a JSON array `[]`, missing required keys, invalid types).
- **Decision:** Validate both JSON syntax and top-level schema (`dict` containing `next_id: int >= 1`, `expenses: list`, `budgets: dict`, plus valid field formats on load). Raise `StorageError` (exit code `1`) without modifying or overwriting the file.

### 8. Exit Code Contract (REQ-09)
- **Decision:**
  - `0`: Command succeeded.
  - `1`: Domain, validation, storage, CSV import, or I/O error (human-readable message on `stderr`, no Python traceback).
  - `2`: CLI argument/usage error (handled by `argparse`).
