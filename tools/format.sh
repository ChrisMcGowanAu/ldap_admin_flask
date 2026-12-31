#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

# Explicitly requested formatting; do not run from qa.sh.
venv/bin/isort . --skip config.py
venv/bin/black .
