#!/usr/bin/env bash

set -Eeuo pipefail

# ==========================================
# 1. Validate required environment variables
# BUILD_CONFIGURATION is Release or debug
# ==========================================

: "${CODE_REPO:?CODE_REPO is required}"
: "${TEST_PROJECT:?TEST_PROJECT is required}"
: "${BUILD_CONFIGURATION:?BUILD_CONFIGURATION is required}"
: "${RESULTS_DIR:?RESULTS_DIR is required}"

# ==========================================
# 2. Prepare execution environment
# ==========================================

mkdir -p "$RESULTS_DIR"

cd "$CODE_REPO"

test_project="$CODE_REPO/$TEST_PROJECT"
pwd
ls -al "$test_project"
# loopking for .csproj file
if [[ ! -f "$test_project" ]]; then

    echo "##vso[task.logissue type=error]Test project not found"

    exit 1

fi

echo "Test project: $TEST_PROJECT"
echo "Configuration: $BUILD_CONFIGURATION"
echo "Results directory: $RESULTS_DIR"

# ==========================================
# 3. Execute unit tests
# ==========================================

set +e

dotnet test "$test_project" \
    --configuration "$BUILD_CONFIGURATION" \
    --no-build \
    --no-restore \
    --settings "$CODE_REPO/coverlet.runsettings" \
    --collect "XPlat Code Coverage" \
    --logger "trx;LogFileName=unit-tests.trx" \
    --results-directory "$RESULTS_DIR" \
    2>&1 | tee "$RESULTS_DIR/unit-tests.log"

statuses=("${PIPESTATUS[@]}")

set -e

test_exit_code="${statuses[0]}"
log_exit_code="${statuses[1]}"

# ==========================================
# 4. Record execution status
# ==========================================

printf '%s\n' "$test_exit_code" \
    > "$RESULTS_DIR/test-exit-code.txt"

# ==========================================
# 5. Enforce test quality gate
# ==========================================

if [[ "$test_exit_code" -ne 0 ]]; then

    echo "##vso[task.logissue type=error]Unit tests failed"

    exit "$test_exit_code"

fi

if [[ "$log_exit_code" -ne 0 ]]; then

    echo "##vso[task.logissue type=error]Unable to save test logs"

    exit 1

fi

if [[ ! -s "$RESULTS_DIR/unit-tests.trx" ]]; then

    echo "##vso[task.logissue type=error]Test report is missing"

    exit 1

fi

echo "Unit test execution completed."