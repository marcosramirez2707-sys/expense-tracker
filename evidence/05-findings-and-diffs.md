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
