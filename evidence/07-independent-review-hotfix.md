# 07 — Independent Review and Hotfix v1.1.1

**Date:** 2026-12-12
**Reviewed version:** `v1.1.0` (`main`, commit `170b191`) and `develop` (`4203a10`)

## Who did what, and why the fix was not made with Antigravity

| Step | Who | Where it is recorded |
|---|---|---|
| Review of `v1.1.0` against `requirements.md` and the assignment, outside the acceptance examples | Claude (Anthropic), an AI assistant other than the coding agent, at our request | this file |
| Specification update, 15 regression tests and the code fix | Claude, as commits authored by `Claude <noreply@anthropic.com>` | `git log main..hotfix/1.1.1` |
| Tests, acceptance examples and AC-07 on our Windows machine, with the official Docker image | Us (Amanda) | `02`, `03` and `04`, v1.1.1 sections |
| Review of the pull request, merges into `main` and `develop`, tag `v1.1.1` | Us | merge commits and tag in `06-git-history.txt` |

**Why outside Antigravity.** After releasing `v1.1.0` we asked a different AI assistant to review the delivered repository against the assignment. The 90 generated tests had been written by the same agent that wrote the code and only mirrored our acceptance examples; this review was outside that loop, and it found D1 to D6 below. It came with regression tests that reproduce the defects (12 of them fail on `v1.1.0`) and a fix that makes them pass. We kept that fix instead of asking Antigravity to redo it, and checked it ourselves before merging: the regression tests define the expected behaviour no matter who wrote the code. The code changes in `hotfix/1.1.1` are therefore **not** Antigravity's. This file records them as a human-directed intervention, as sections 4 and 6 of the assignment require.

**Review environment (Claude):** Linux, Python 3.12.3, pytest 9.2.0. Docker Hub was not reachable there, so every Docker result for v1.1.1 comes from our Windows machine with the official `python:3.12-slim` image (`02`, `03`, `04`).

---

## Why the 90 generated tests did not catch these defects

All 90 tests passed in `v1.1.0` (local and Docker). The generated tests mirror the acceptance examples and the valid/invalid tables in `requirements.md`; none probe size limits, malformed CSV *syntax* (as opposed to invalid values), blank lines, or unusual JSON structure. Passing generated tests did not establish correctness (assignment section 5).

## Findings

| ID | Requirement | Result in `v1.1.0` (reproduced) | Cause | Correction in `hotfix/1.1.1` |
|---|---|---|---|---|
| D1 | REQ-09, REQ-10 | `add --amount 99999999999999999999999999999` printed a `decimal.InvalidOperation` traceback. Two accepted 26-digit amounts made `summary` crash the same way. A huge amount in the JSON file or `--warn-threshold` crashed too. | `parse_amount()` called `quantize()` on unbounded values; `Decimal` has 28 significant digits by default. No maximum was specified. | `MAX_AMOUNT = 999999999.99` checked **before** `quantize()`; `--warn-threshold` checks its own `(0, 100]` range first (`validators.py`). REQ-01/REQ-04 revised. |
| D2 | REQ-08 | A CSV with an unclosed quote was imported "successfully": `Imported 1 expense(s)`, and the description contained the next two rows. **Silent data loss, exit code 0.** | `csv.DictReader` default (non-strict) mode merges the rest of the file into the quoted field. | `csv.DictReader(handle, strict=True)`; `csv.Error` becomes `ImportErrorData` ("malformed CSV ... near line N"), so the whole import is rejected (`csv_serializer.py`). |
| D3 | REQ-08, REQ-09 | A field longer than 131072 characters escaped as a `_csv.Error` traceback. A blank line before an invalid row made the error say `Row 3` for a row on line 4. | `csv.Error` was not caught; row numbers came from `enumerate()`, which counts records, not file lines (contradicts decision 6 in `01-ambiguity-review.md`). | Same `csv.Error` handling as D2; row numbers now use `reader.line_num` (physical line, header = 1). |
| D4 | REQ-11 | A deeply nested JSON storage file escaped as a `RecursionError` traceback. | Only `json.JSONDecodeError` was handled. | `RecursionError` becomes `StorageError` (`json_repository.py`). |
| D5 | Assignment §5 (reproducible README) | Following the README literally (`pip install -r requirements-dev.txt`, then `python -m expense_tracker list`) failed with `No module named expense_tracker`; the venv creation step was missing. | `requirements-dev.txt` installs only pytest; the package itself was never installed. | README gives exact Windows and macOS/Linux commands, including `python -m venv .venv` and `pip install -e .`; adds Docker help, CSV bind-mount commands and a Dockerfile table. |
| D6 | Traceability | `--warn-threshold` (v1.1.0) existed only in code and README; `requirements.md` had no requirement or acceptance example for it. | The post-release change updated code/tests/README but not the specification. | REQ-13 and AC-08 added; revision history in `requirements.md` §7; plan steps 8–9 updated. |

Also aligned with the course Dockerfile model (scope extension, not a defect): `LABEL description=...`, `CMD ["--help"]` as default arguments for the `ENTRYPOINT`, a comment per instruction, and no `EXPOSE` because the CLI is not a server. `.dockerignore` now excludes `deliverables/`, PDFs, PPTX and ZIP files.

## Before the fix: new regression tests run against `v1.1.0` code

Tests were written first and run against the unchanged `v1.1.0` source:

```text
FAILED tests/test_cli_acceptance.py::test_ac09_huge_amount_is_rejected_without_traceback
FAILED tests/test_cli_acceptance.py::test_ac10_csv_with_unclosed_quote_is_rejected_atomically
FAILED tests/test_csv_serializer.py::test_parse_rejects_unclosed_quote_instead_of_swallowing_rows
FAILED tests/test_csv_serializer.py::test_parse_rejects_text_after_closing_quote
FAILED tests/test_csv_serializer.py::test_parse_reports_oversized_field_without_traceback
FAILED tests/test_csv_serializer.py::test_row_numbers_are_physical_line_numbers_with_blank_lines
FAILED tests/test_json_repository.py::test_corrupted_storage_raises_without_overwriting[amount-above-maximum]
FAILED tests/test_json_repository.py::test_deeply_nested_json_is_reported_as_corrupted
FAILED tests/test_validators.py::test_parse_warn_threshold_invalid[99999999999999999999999999999]
FAILED tests/test_validators.py::test_parse_amount_rejects_values_above_maximum[1000000000]
FAILED tests/test_validators.py::test_parse_amount_rejects_values_above_maximum[99999999999999999999999999999]
FAILED tests/test_validators.py::test_parse_amount_rejects_values_above_maximum[raw2]
12 failed, 93 passed
```

Example failure outputs (`v1.1.0`, in Claude's review environment):

```text
$ python -m expense_tracker add --date 2026-03-10 --category food --amount 99999999999999999999999999999 --description big
Traceback (most recent call last):
  ...
  File ".../expense_tracker/domain/validators.py", line 81, in parse_amount
    return value.quantize(_TWO_PLACES)
decimal.InvalidOperation: [<class 'decimal.InvalidOperation'>]
[exit_code=1]

$ cat swallow.csv
date,category,amount,description
2026-03-01,food,1.00,"Lunch
2026-03-02,food,2.00,Dinner
2026-03-03,food,3.00,Snack
$ python -m expense_tracker --data-file sw.json import --input swallow.csv
Imported 1 expense(s) from swallow.csv
[exit_code=0]
stored description: 'Lunch\n2026-03-02,food,2.00,Dinner\n2026-03-03,food,3.00,Snack'
```

## After the fix

`pytest -v`: **105 passed** (90 original + 15 new) in the review environment. Our own runs on Windows, locally and inside the Docker image, are in `02` (v1.1.1 section).

```text
$ python -m expense_tracker --data-file d1.json add --date 2026-03-10 --category food --amount 99999999999999999999999999999 --description big
Error: Invalid amount '99999999999999999999999999999': must not exceed 999999999.99.
[exit_code=1]

$ python -m expense_tracker --data-file sw.json import --input swallow.csv
Error: CSV import aborted; no records were saved: malformed CSV in 'swallow.csv' near line 2: unexpected end of data.
[exit_code=1]

$ python -m expense_tracker --data-file d5.json import --input big.csv
Error: CSV import aborted; no records were saved: malformed CSV in 'big.csv' near line 2: field larger than field limit (131072).
[exit_code=1]

$ python -m expense_tracker --data-file d8.json import --input blank.csv
Error: CSV import aborted; no records were saved:
  - Row 4: Invalid date '2026-03-99': not a valid calendar date.
[exit_code=1]

$ python -m expense_tracker --data-file d11.json list
Error: Corrupted JSON storage file 'd11.json': nesting is too deep to load.
[exit_code=1]
```

No data file was created by any of the rejected commands. We then re-ran the acceptance examples ourselves, each command in a new Docker container on Windows: AC-01 to AC-06 and AC-08 to AC-10 in `03`, AC-07 in `04`. `03` also runs AC-10 against an image built from the `v1.1.0` tag, so the same file shows the defect before the fix and the rejection after it.

## Observations not changed in this hotfix (for the report)

- **Misplaced validation responsibility:** `ExpenseService.add_expense()` validates single expenses, but for imports the field validation loop lives in `CsvExpenseSerializer` (infrastructure). A second import format would have to repeat that loop, so the OCP/Strategy benefit claimed in the plan only partly holds. A simpler split: the serializer returns raw rows and the service validates them with the same validators.
- **Port uses anonymous tuples:** `parse_expenses()` returns `list[tuple[date, str, Decimal, str]]` instead of a named type.
- **Repository test double:** only the 6 tests in `tests/test_service.py` use `InMemoryExpenseRepository` (7 in v1.1.1); the 65 validator tests (70 in v1.1.1) are pure functions and do not depend on the Repository pattern.
- **GitFlow timing (from `git log --format='%h %ad'`):** the whole history after the specification was created between 19:23:42 and 19:32:52 on 2026-12-11. Each feature branch was merged into `develop` 0–1 s after its last commit, and each release branch was committed, merged into `main` and tagged within one second, so no review took place before merging.
