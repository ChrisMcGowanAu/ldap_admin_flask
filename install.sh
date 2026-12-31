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

# Check configuration before creating a venv, installing packages or running checks.
if [[ ! -f config.py || -L config.py ]]; then
    cat >&2 <<'EOF'
Installation stopped: config.py must be a regular, non-symlink file.

As the account that will run the application, create and edit your configuration:
    install -m 600 config_example.py config.py
    vim config.py
For a school setup, use config_school.py instead of config_example.py.

Run ./install.sh again after configuring your site.
EOF
    exit 1
fi

if [[ ! -O config.py ]]; then
    echo "Installation stopped: config.py must be owned by the account running this installer." >&2
    echo "Use the application service account; do not copy credentials or run as root to bypass this check." >&2
    exit 1
fi

# Never allow other local users to read or write the LDAP bind credentials.
chmod 600 -- config.py
if [[ ! -r config.py ]]; then
    echo "Installation stopped: config.py is not readable by its owner." >&2
    exit 1
fi

if cmp -s config.py config_example.py || cmp -s config.py config_school.py; then
    echo "Installation stopped: edit config.py for your site before continuing." >&2
    exit 1
fi

# Compile without importing the configuration or creating bytecode.
python3 -c 'from pathlib import Path; compile(Path("config.py").read_bytes(), "config.py", "exec")'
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
