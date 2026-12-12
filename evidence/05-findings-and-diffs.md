# 05 — Findings, Limitations & Diffs

This log records real technical findings, edge cases caught during verification, and post-release changes with exact causes and verification results.

---

## v1.0.0 Verification Findings

### Finding 1 — `argparse` Subparser Clobbering Global `--data-file`
- **Context:** `AC-05` invokes `--data-file` *before* the subcommand (`python -m expense_tracker --data-file /tmp/other.json import ...`), while users may also pass `--data-file` *after* the subcommand.
- **Cause:** Defining `--data-file` with the same `dest` on both the root parser and subparsers causes the subparser's default (`None`) to overwrite the root parser's value.
- **Resolution:** Used distinct destinations (`global_data_file` and `sub_data_file`) in `src/expense_tracker/infrastructure/cli.py` and resolved `chosen_data_file = args.sub_data_file or args.global_data_file`.
- **Verification:** Covered by `test_ac05_export_and_import_valid_csv` and `test_ac03_reject_invalid_expense_input` (both pass locally and in Docker).

### Finding 2 — Docker Persistence Alignment with `AC-07`
- **Context:** `AC-07` mounts `-v expense_data:/data` without passing `--data-file` or `-e EXPENSE_DATA_PATH`.
- **Cause:** Local default is `./data/expenses.json`, which inside `/app` would resolve to `/app/data/expenses.json` rather than `/data/expenses.json`.
- **Resolution:** Configured `ENV EXPENSE_DATA_PATH=/data/expenses.json` and `VOLUME ["/data"]` in `Dockerfile`.
- **Verification:** Confirmed in `evidence/04-docker-persistence.log`: Container #2 reads the expense written by Container #1 after Container #1 is removed (`--rm`).

### Finding 3 — Windows PowerShell 5.1 Native `stderr` Wrapping
- **Context:** Initial manual acceptance run in Windows PowerShell 5.1 used `2>&1 | Out-String` to log CLI output.
- **Observation:** PowerShell 5.1 wrapped the CLI's clean `stderr` message (`Error: Invalid date ...`) in a `NativeCommandError / RemoteException` block, even though the Python CLI itself emitted no traceback.
- **Resolution:** Verified raw `stdout`/`stderr` streams directly via Python `subprocess.run(..., capture_output=True)` for `evidence/03-acceptance-checks.log` and `tests/test_cli_acceptance.py`.

### Known Limitations (v1.0.0)
- **Concurrency:** `JsonExpenseRepository` uses atomic `os.replace()` writes to prevent partial/torn files, but does not acquire cross-process file locks (appropriate for single-user CLI; concurrent writers would require OS locking or SQLite).
- **Edit/Delete:** Out of scope for `v1.0.0` per `requirements.md` Section 6.

---

## v1.1.0 Post-Release Change (`feature/budget-alerts`)

### Scope
Added optional `--warn-threshold <pct>` flag (`0.01`–`100`) to `summary --month <YYYY-MM>` so users can flag categories approaching or exceeding their monthly budget without breaking the default `v1.0.0` 4-column output.

### Diff Summary (`v1.0.0..release/v1.1.0`)
```text
 README.md                                  |  3 +-
 pyproject.toml                             |  2 +-
 src/expense_tracker/__init__.py            |  2 +-
 src/expense_tracker/application/service.py | 26 +++++++++-
 src/expense_tracker/domain/models.py       |  2 +
 src/expense_tracker/domain/validators.py   | 10 ++++
 src/expense_tracker/infrastructure/cli.py  | 51 +++++++++++++++-----
 tests/test_cli_acceptance.py               | 77 ++++++++++++++++++++++++++++++
 tests/test_service.py                      | 22 +++++++++
 tests/test_validators.py                   | 20 ++++++++
```

### Manual CLI Verification
```text
$ python -m expense_tracker summary --month 2026-03 --warn-threshold 80
Monthly Summary: 2026-03
CATEGORY   SPENT  BUDGET  REMAINING  STATUS
---------  -----  ------  ---------  --------
food       85.00  100.00      15.00  WARNING
leisure    10.00  100.00      90.00  OK
transport  20.00   15.00      -5.00  EXCEEDED
Total spent: 115.00
```

### Automated Verification
- Local `.venv` (`Python 3.13.14`): **90 passed**.
- Docker `python:3.12-slim` (`docker run --rm --entrypoint pytest expense-tracker -v`): **90 passed**.

---

## v1.1.1 Hotfix (`hotfix/1.1.1`, from `main`)

Independent review of `v1.1.0` found released defects that the 90 generated tests did not cover: a `decimal.InvalidOperation` traceback for very large amounts (REQ-09/REQ-10), silent data loss when a CSV has an unclosed quote (REQ-08), uncaught `csv.Error` and `RecursionError` tracebacks (REQ-09/REQ-11), shifted CSV row numbers after blank lines, non-reproducible local README commands, and the `--warn-threshold` change missing from `requirements.md`. Details, before/after outputs and the correction: `evidence/07-independent-review-hotfix.md`.

- Regression tests written first: **12 failed, 93 passed** against the `v1.1.0` code.
- After the fix: **105 passed** locally and inside Docker.
- These code changes were prepared outside the Antigravity session by another AI assistant (Claude) and checked by us on Windows; `07` records who did what and why.

