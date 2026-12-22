#!/usr/bin/env python3

import json
import os
import sys
import xml.etree.ElementTree as ET

from pathlib import Path
from decimal import Decimal
from datetime import datetime, timezone


def fail(message):

    print(f"##vso[task.logissue type=error]{message}")

    sys.exit(1)


# ==========================================
# 1. Read pipeline configuration
# ==========================================

results_dir = Path(os.environ["RESULTS_DIR"])

threshold = Decimal(
    os.environ.get("COVERAGE_THRESHOLD", "85")
)

if not Decimal("85") <= threshold <= Decimal("100"):

    fail("Coverage threshold must be between 85 and 100.")


# ==========================================
# 2. Locate coverage report
# ==========================================

coverage_files = list(
    results_dir.rglob("*.xml")
)

print(len(coverage_files))

if not coverage_files:

    fail("No Cobertura coverage report was generated.")

# if len(coverage_files) > 1:
#     coverage_files = coverage_files[0]
    # fail(
    #     "Expected one coverage report. "
    #     "Merge multiple project reports before evaluation."
    # )

coverage_file = coverage_files[0]

print(f"Coverage report: {coverage_file}")


# ==========================================
# 3. Parse coverage report
# ==========================================

root = ET.parse(coverage_file).getroot()

lines_covered = int(root.attrib["lines-covered"]) # Line cover
 
lines_valid = int(root.attrib["lines-valid"]) # Total lines

branches_covered = int(
    root.attrib.get("branches-covered", "0")
)

branches_valid = int(
    root.attrib.get("branches-valid", "0")
)

if lines_valid <= 0:

    fail("Coverage report contains no coverable lines.")

if not 0 <= lines_covered <= lines_valid:

    fail("Invalid line coverage counters.")

if not 0 <= branches_covered <= branches_valid:

    fail("Invalid branch coverage counters.")


# ==========================================
# 4. Calculate actual coverage
# ==========================================

line_coverage = (
    Decimal(lines_covered)
    / Decimal(lines_valid)
    * Decimal("100")
)

branch_coverage = (
    Decimal(branches_covered)
    / Decimal(branches_valid)
    * Decimal("100")
    if branches_valid > 0
    else None
)

coverage_passed = (
    Decimal(lines_covered) * 100
    >= threshold * Decimal(lines_valid)
)


# ==========================================
# 5. Read unit test counters
# ==========================================

trx_files = list(results_dir.rglob("*.trx"))

if not trx_files:

    fail("No TRX test report was generated.")

total_tests = 0
passed_tests = 0
failed_tests = 0
executed_tests = 0

for trx_file in trx_files:

    trx_root = ET.parse(trx_file).getroot()

    counters = trx_root.find(
        ".//{*}ResultSummary/{*}Counters"
    )

    if counters is None:

        fail(f"Invalid TRX report: {trx_file.name}")

    total_tests += int(
        counters.attrib.get("total", "0")
    )

    passed_tests += int(
        counters.attrib.get("passed", "0")
    )

    failed_tests += int(
        counters.attrib.get("failed", "0")
    )

    executed_tests += int(
        counters.attrib.get("executed", "0")
    )


exit_code_file = results_dir / "test-exit-code.txt"

test_exit_code = (
    int(exit_code_file.read_text().strip())
    if exit_code_file.exists()
    else -1
)

tests_passed = (
    test_exit_code == 0
    and total_tests > 0
    and executed_tests > 0
    and passed_tests == total_tests
    and failed_tests == 0
)

quality_gate_passed = (
    coverage_passed and tests_passed
)


# ==========================================
# 6. Generate audit summary to be sent to Nexsu for Audit
# ==========================================

summary = {

    "timestamp": datetime.now(timezone.utc).isoformat(),

    "application": os.environ.get(
        "APPLICATION_NAME",
        "KBL_TEST_COVERAGE"
    ),

    "buildId": os.environ.get("BUILD_BUILDID"),

    "commit": os.environ.get("BUILD_SOURCEVERSION"),

    "tests": {

        "total": total_tests,

        "executed": executed_tests,

        "passed": passed_tests,

        "failed": failed_tests,

        "exitCode": test_exit_code,

        "status": "PASSED" if tests_passed else "FAILED"

    },

    "coverage": {

        "threshold": float(threshold),

        "lineCoverage": float(line_coverage),

        "branchCoverage": (
            float(branch_coverage)
            if branch_coverage is not None
            else None
        ),

        "linesCovered": lines_covered,

        "linesValid": lines_valid,

        "status": (
            "PASSED" if coverage_passed else "FAILED"
        )

    },

    "qualityGate": (
        "PASSED" if quality_gate_passed else "FAILED"
    )

}

summary_file = results_dir / "quality-gate-summary.json"

summary_file.write_text(
    json.dumps(summary, indent=4),
    encoding="utf-8"
)


# ==========================================
# 7. Print coverage results
# ==========================================

print("=" * 60)

print("UNIT TEST QUALITY GATE")

print("=" * 60)

print(f"Total tests:        {total_tests}")
print(f"Passed tests:       {passed_tests}")
print(f"Failed tests:       {failed_tests}")
print(f"Covered lines:      {lines_covered}")
print(f"Coverable lines:    {lines_valid}")
print(f"Line coverage:      {line_coverage:.2f}%")
print(f"Required coverage:  {threshold}%")

if branch_coverage is not None:

    print(f"Branch coverage:    {branch_coverage:.2f}%")

print(f"Quality gate:       {summary['qualityGate']}")

print("=" * 60)


# ==========================================
# 8. Expose pipeline variables
# ==========================================

print(
    "##vso[task.setvariable "
    "variable=lineCoverage;isOutput=true]"
    f"{line_coverage:.6f}"
)

print(
    "##vso[task.setvariable "
    "variable=qualityGate;isOutput=true]"
    f"{summary['qualityGate']}"
)


# ==========================================
# 9. Enforce quality gate
# ==========================================

if not coverage_passed:

    fail(
        f"Line coverage {line_coverage:.6f}% "
        f"is below the required {threshold}%."
    )

if not tests_passed:

    fail("Unit test quality gate failed.")

print("All unit test quality requirements satisfied.")

sys.exit(0)