#!/usr/bin/env bash
set -euo pipefail
umask 077

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

with_dev=false
case "${1:-}" in
    "") ;;
    --dev) with_dev=true ;;
    *) echo "Usage: $0 [--dev]" >&2; exit 2 ;;
esac
if (( $# > 1 )); then
    echo "Usage: $0 [--dev]" >&2
    exit 2
fi

# Validate the trusted owner-only configuration before dependencies are installed.
# The checker preserves existing settings and never performs network requests
# unless explicitly asked (the installer never requests a live bind).
if ! python3 tools/configure.py --check --fix-permissions; then
    echo "Installation stopped: configuration checks failed." >&2
    echo "For a new installation run: python3 tools/configure.py" >&2
    echo "For an existing configuration run: python3 tools/configure.py --check" >&2
    exit 1
fi
export PYTHONDONTWRITEBYTECODE=1

if [[ ! -f requirements.locked.txt ]]; then
    echo "Installation stopped: requirements.locked.txt is missing." >&2
    exit 1
fi

if [[ ! -x venv/bin/python ]]; then
    python3 -m venv venv
fi

venv/bin/python -m pip install -r requirements.locked.txt
venv/bin/python -m pip check
bash tools/smoke_imports.sh

if "$with_dev"; then
    venv/bin/python -m pip install -r requirements.locked.txt -r requirements-dev.txt
    venv/bin/python -m pip check
    bash tools/qa.sh
fi

cat <<'EOF'
Installation checks passed.
config.py is owner-only (mode 600).
The existing checkout and configuration have been preserved.

No service has been started or restarted.
Review the systemd service account and follow INSTALL.md before starting the application.
EOF
