#!/usr/bin/env bash
set -euo pipefail

# Run from the repository root, regardless of the caller's working directory.
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

if [[ ! -x venv/bin/python ]]; then
    echo "Missing virtual environment: create venv and install dependencies first." >&2
    exit 1
fi

output=$(mktemp)
trap 'rm -f -- "$output"' EXIT
failed=0

run_check() {
    local label=$1
    shift
    if "$@" >"$output" 2>&1; then
        printf '%-28s PASS\n' "$label"
    else
        printf '%-28s FAIL\n' "$label"
        cat "$output"
        failed=$((failed + 1))
    fi
}

printf 'LDAP Admin Quality Assurance\n============================\n'
run_check 'Import ordering' venv/bin/isort . --check-only --skip config.py
run_check 'Code formatting' venv/bin/black . --check
run_check 'Static analysis' venv/bin/ruff check . --no-fix
run_check 'Module imports' bash tools/smoke_imports.sh
run_check 'Unit tests' venv/bin/python -m pytest -q

if (( failed > 0 )); then
    printf '\nQA FAILED (%d check(s) failed)\n' "$failed"
    exit 1
fi
printf '\nQA PASSED\n'
