from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_coverage.py"
SPEC = importlib.util.spec_from_file_location("check_coverage", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
check_coverage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_coverage)


def _write(path: Path, totals: dict[str, object]) -> Path:
    path.write_text(json.dumps({"totals": totals}), encoding="utf-8")
    return path


def test_statement_threshold_failure(tmp_path: Path) -> None:
    report = _write(
        tmp_path / "coverage.json",
        {
            "covered_lines": 89,
            "num_statements": 100,
            "covered_branches": 80,
            "num_branches": 100,
        },
    )
    assert check_coverage.main([str(report)]) == 1


def test_branch_threshold_failure(tmp_path: Path) -> None:
    report = _write(
        tmp_path / "coverage.json",
        {
            "covered_lines": 90,
            "num_statements": 100,
            "covered_branches": 79,
            "num_branches": 100,
        },
    )
    assert check_coverage.main([str(report)]) == 1


def test_both_thresholds_passing(tmp_path: Path) -> None:
    report = _write(
        tmp_path / "coverage.json",
        {
            "covered_lines": 90,
            "num_statements": 100,
            "covered_branches": 80,
            "num_branches": 100,
        },
    )
    assert check_coverage.main([str(report)]) == 0


def test_malformed_coverage_report(tmp_path: Path) -> None:
    path = tmp_path / "coverage.json"
    path.write_text("{not json", encoding="utf-8")
    assert check_coverage.main([str(path)]) == 2
    path.write_text(json.dumps({"files": {}}), encoding="utf-8")
    assert check_coverage.main([str(path)]) == 2
    path.write_text(
        json.dumps(
            {
                "totals": {
                    "covered_lines": "x",
                    "num_statements": 10,
                    "covered_branches": 1,
                    "num_branches": 1,
                }
            }
        ),
        encoding="utf-8",
    )
    assert check_coverage.main([str(path)]) == 2


def test_zero_applicable_branches(tmp_path: Path) -> None:
    report = _write(
        tmp_path / "coverage.json",
        {
            "covered_lines": 90,
            "num_statements": 100,
            "covered_branches": 0,
            "num_branches": 0,
        },
    )
    result = check_coverage.evaluate_totals(
        json.loads(report.read_text(encoding="utf-8"))["totals"]
    )
    assert result["branch_pass"] is True
    assert result["branch_coverage"] is None
    assert check_coverage.main([str(report)]) == 0


def test_exact_counts_not_rounded_display() -> None:
    # 799/1000 = 79.9%, which rounds to 80% but must fail the exact branch gate.
    result = check_coverage.evaluate_totals(
        {
            "covered_lines": 900,
            "num_statements": 1000,
            "covered_branches": 799,
            "num_branches": 1000,
        }
    )
    assert result["branch_pass"] is False
    with pytest.raises(check_coverage.CoverageReportError):
        check_coverage.evaluate_totals(
            {
                "covered_lines": 1,
                "num_statements": 0,
                "covered_branches": 0,
                "num_branches": 0,
            }
        )
