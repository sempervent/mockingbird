#!/usr/bin/env python3
"""Independent statement and branch coverage gates.

Consumes coverage.py JSON output and compares exact counts:

    statement_coverage = covered_lines / total_statements
    branch_coverage = covered_branches / total_branches
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

STATEMENT_NUMERATOR = 90
STATEMENT_DENOMINATOR = 100
BRANCH_NUMERATOR = 80
BRANCH_DENOMINATOR = 100


class CoverageReportError(ValueError):
    """Raised when coverage JSON cannot be used for acceptance."""


def load_report(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CoverageReportError(f"malformed coverage report: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("totals"), dict):
        raise CoverageReportError("malformed coverage report: missing totals")
    return payload


def _require_count(totals: dict[str, Any], key: str) -> int:
    value = totals.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise CoverageReportError(f"malformed coverage report: {key}")
    return value


def evaluate_totals(totals: dict[str, Any]) -> dict[str, Any]:
    covered_lines = _require_count(totals, "covered_lines")
    num_statements = _require_count(totals, "num_statements")
    covered_branches = _require_count(totals, "covered_branches")
    num_branches = _require_count(totals, "num_branches")
    if num_statements == 0:
        raise CoverageReportError("malformed coverage report: zero statements")
    if covered_lines > num_statements:
        raise CoverageReportError("malformed coverage report: covered_lines exceeds statements")
    if covered_branches > num_branches:
        raise CoverageReportError("malformed coverage report: covered_branches exceeds branches")

    statement_pass = covered_lines * STATEMENT_DENOMINATOR >= num_statements * STATEMENT_NUMERATOR
    if num_branches == 0:
        branch_pass = True
        branch_ratio = None
    else:
        branch_pass = covered_branches * BRANCH_DENOMINATOR >= num_branches * BRANCH_NUMERATOR
        branch_ratio = covered_branches / num_branches
    return {
        "covered_lines": covered_lines,
        "num_statements": num_statements,
        "covered_branches": covered_branches,
        "num_branches": num_branches,
        "statement_coverage": covered_lines / num_statements,
        "branch_coverage": branch_ratio,
        "statement_pass": statement_pass,
        "branch_pass": branch_pass,
        "passed": statement_pass and branch_pass,
    }


def format_result(result: dict[str, Any]) -> str:
    lines = [
        "statement_coverage="
        f"{result['covered_lines']}/{result['num_statements']} "
        f"({result['statement_coverage']:.6f})",
    ]
    if result["num_branches"] == 0:
        lines.append("branch_coverage=0/0 (zero applicable branches)")
    else:
        lines.append(
            "branch_coverage="
            f"{result['covered_branches']}/{result['num_branches']} "
            f"({result['branch_coverage']:.6f})"
        )
    lines.append("coverage gates passed" if result["passed"] else "coverage gates failed")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    path = Path(args[0] if args else "coverage.json")
    try:
        report = load_report(path)
        result = evaluate_totals(report["totals"])
    except CoverageReportError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(format_result(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
