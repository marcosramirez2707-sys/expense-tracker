"""End-to-end CLI acceptance tests (AC-01 through AC-04 + error handling)."""

import os
from pathlib import Path
import subprocess
import sys


def run_module_cli(
    args: list[str],
    *,
    env_override: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    repo_root = Path(__file__).resolve().parents[1]
    existing_pythonpath = env.get("PYTHONPATH", "")
    src_path = str(repo_root / "src")
    env["PYTHONPATH"] = (
        f"{src_path}{os.pathsep}{existing_pythonpath}" if existing_pythonpath else src_path
    )
    if env_override:
        env.update(env_override)
    return subprocess.run(
        [sys.executable, "-m", "expense_tracker", *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def test_ac01_ac02_ac04_end_to_end_flow(tmp_path: Path) -> None:
    data_file = tmp_path / "expenses.json"
    env = {"EXPENSE_DATA_PATH": str(data_file)}

    # AC-01: Add expenses and list them sorted by date asc
    r1 = run_module_cli(
        [
            "add",
            "--date",
            "2026-03-10",
            "--category",
            " Food ",
            "--amount",
            "12.50",
            "--description",
            "Campus lunch",
        ],
        env_override=env,
    )
    assert r1.returncode == 0, r1.stderr

    r2 = run_module_cli(
        [
            "add",
            "--date",
            "2026-03-05",
            "--category",
            "transport",
            "--amount",
            "20",
            "--description",
            "Bus card",
        ],
        env_override=env,
    )
    assert r2.returncode == 0, r2.stderr

    r_list = run_module_cli(["list"], env_override=env)
    assert r_list.returncode == 0, r_list.stderr
    lines = r_list.stdout.splitlines()
    idx_bus = next(i for i, line in enumerate(lines) if "Bus card" in line)
    idx_lunch = next(i for i, line in enumerate(lines) if "Campus lunch" in line)
    assert idx_bus < idx_lunch
    assert "20.00" in lines[idx_bus]
    assert "12.50" in lines[idx_lunch]
    assert "food" in lines[idx_lunch]

    # AC-02: Set budgets and view monthly summary
    b1 = run_module_cli(
        ["set-budget", "--month", "2026-03", "--category", "food", "--amount", "100.00"],
        env_override=env,
    )
    b2 = run_module_cli(
        [
            "set-budget",
            "--month",
            "2026-03",
            "--category",
            "transport",
            "--amount",
            "15.00",
        ],
        env_override=env,
    )
    assert b1.returncode == 0 and b2.returncode == 0

    r_sum = run_module_cli(["summary", "--month", "2026-03"], env_override=env)
    assert r_sum.returncode == 0, r_sum.stderr
    assert "food" in r_sum.stdout and "87.50" in r_sum.stdout
    assert "transport" in r_sum.stdout and "-5.00" in r_sum.stdout
    assert "Total spent: 32.50" in r_sum.stdout

    # AC-04: Filter expenses by category and date range
    r_filt = run_module_cli(
        [
            "list",
            "--category",
            "FOOD",
            "--from",
            "2026-03-08",
            "--to",
            "2026-03-15",
        ],
        env_override=env,
    )
    assert r_filt.returncode == 0, r_filt.stderr
    assert "Campus lunch" in r_filt.stdout
    assert "Bus card" not in r_filt.stdout


def test_ac03_reject_invalid_expense_input(tmp_path: Path) -> None:
    data_file = tmp_path / "expenses.json"
    res = run_module_cli(
        [
            "--data-file",
            str(data_file),
            "add",
            "--date",
            "2026-02-30",
            "--category",
            "food",
            "--amount",
            "-10",
            "--description",
            "Bad",
        ]
    )
    assert res.returncode == 1
    assert "Error:" in res.stderr
    assert "Traceback" not in res.stderr
    assert not data_file.exists()


def test_corrupted_storage_cli_exits_cleanly_with_code_1(tmp_path: Path) -> None:
    data_file = tmp_path / "broken.json"
    data_file.write_text("{broken", encoding="utf-8")

    res = run_module_cli(["--data-file", str(data_file), "list"])
    assert res.returncode == 1
    assert "Error:" in res.stderr
    assert "Traceback" not in res.stderr
    assert data_file.read_text(encoding="utf-8") == "{broken"


def test_cli_argument_error_exits_with_code_2() -> None:
    res = run_module_cli(["add", "--date", "2026-03-10"])
    assert res.returncode == 2
    assert "Traceback" not in res.stderr


def test_ac05_export_and_import_valid_csv(tmp_path: Path) -> None:
    src_data = tmp_path / "source.json"
    dst_data = tmp_path / "other.json"
    out_csv = tmp_path / "out.csv"

    assert (
        run_module_cli(
            [
                "--data-file",
                str(src_data),
                "add",
                "--date",
                "2026-03-10",
                "--category",
                " Food ",
                "--amount",
                "12.50",
                "--description",
                "Campus lunch",
            ]
        ).returncode
        == 0
    )
    assert (
        run_module_cli(
            [
                "--data-file",
                str(src_data),
                "add",
                "--date",
                "2026-03-05",
                "--category",
                "transport",
                "--amount",
                "20",
                "--description",
                "Bus card",
            ]
        ).returncode
        == 0
    )

    r_exp = run_module_cli(
        ["--data-file", str(src_data), "export", "--output", str(out_csv)]
    )
    assert r_exp.returncode == 0, r_exp.stderr
    csv_lines = out_csv.read_text(encoding="utf-8").splitlines()
    assert csv_lines[0] == "id,date,category,amount,description"
    assert len(csv_lines) == 3

    r_imp = run_module_cli(
        ["--data-file", str(dst_data), "import", "--input", str(out_csv)]
    )
    assert r_imp.returncode == 0, r_imp.stderr

    r_list = run_module_cli(["--data-file", str(dst_data), "list"])
    assert r_list.returncode == 0, r_list.stderr
    assert "Bus card" in r_list.stdout
    assert "Campus lunch" in r_list.stdout


def test_ac06_reject_malformed_csv_atomically(tmp_path: Path) -> None:
    data_file = tmp_path / "expenses.json"
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text(
        "date,category,amount,description\n"
        "2026-03-12,food,9.50,Valid row\n"
        "2026-03-99,food,-3.00,Invalid row\n",
        encoding="utf-8",
    )

    res = run_module_cli(
        ["--data-file", str(data_file), "import", "--input", str(bad_csv)]
    )
    assert res.returncode == 1
    assert "Row 3" in res.stderr
    assert "Traceback" not in res.stderr
    assert not data_file.exists()


def test_summary_warn_threshold_cli(tmp_path: Path) -> None:
    data_file = tmp_path / "alerts.json"
    base = ["--data-file", str(data_file)]

    assert (
        run_module_cli(
            base
            + [
                "add",
                "--date",
                "2026-03-10",
                "--category",
                "food",
                "--amount",
                "85.00",
                "--description",
                "Groceries",
            ]
        ).returncode
        == 0
    )
    assert (
        run_module_cli(
            base
            + [
                "add",
                "--date",
                "2026-03-11",
                "--category",
                "transport",
                "--amount",
                "20.00",
                "--description",
                "Bus card",
            ]
        ).returncode
        == 0
    )
    assert (
        run_module_cli(
            base
            + ["set-budget", "--month", "2026-03", "--category", "food", "--amount", "100.00"]
        ).returncode
        == 0
    )
    assert (
        run_module_cli(
            base
            + [
                "set-budget",
                "--month",
                "2026-03",
                "--category",
                "transport",
                "--amount",
                "15.00",
            ]
        ).returncode
        == 0
    )

    res = run_module_cli(
        base + ["summary", "--month", "2026-03", "--warn-threshold", "80"]
    )
    assert res.returncode == 0, res.stderr
    assert "STATUS" in res.stdout
    assert "WARNING" in res.stdout
    assert "EXCEEDED" in res.stdout

    bad = run_module_cli(
        base + ["summary", "--month", "2026-03", "--warn-threshold", "150"]
    )
    assert bad.returncode == 1
    assert "Error:" in bad.stderr
    assert "Traceback" not in bad.stderr



# --- v1.1.1 hotfix acceptance tests (AC-09, AC-10) ---


def test_ac09_huge_amount_is_rejected_without_traceback(tmp_path: Path) -> None:
    data_file = tmp_path / "expenses.json"
    res = run_module_cli(
        [
            "--data-file",
            str(data_file),
            "add",
            "--date",
            "2026-03-10",
            "--category",
            "food",
            "--amount",
            "99999999999999999999999999999",
            "--description",
            "Typo",
        ]
    )
    assert res.returncode == 1
    assert "must not exceed 999999999.99" in res.stderr
    assert "Traceback" not in res.stderr
    assert not data_file.exists()


def test_ac10_csv_with_unclosed_quote_is_rejected_atomically(tmp_path: Path) -> None:
    data_file = tmp_path / "expenses.json"
    bad_csv = tmp_path / "unclosed_quote.csv"
    bad_csv.write_text(
        "date,category,amount,description\n"
        '2026-03-01,food,1.00,"Lunch\n'
        "2026-03-02,food,2.00,Dinner\n",
        encoding="utf-8",
        newline="",
    )
    res = run_module_cli(
        ["--data-file", str(data_file), "import", "--input", str(bad_csv)]
    )
    assert res.returncode == 1
    assert "malformed CSV" in res.stderr
    assert "Traceback" not in res.stderr
    assert not data_file.exists()
