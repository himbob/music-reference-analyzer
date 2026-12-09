#!/bin/bash
# Install an isolated Python environment without touching existing DAW files.
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"
"$PYTHON" -c 'import sys; assert (3,10)<=sys.version_info[:2]<(3,14), "Python 3.10–3.13 required (3.11 or 3.12 recommended)"'
"$PYTHON" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[ui,test]'
.venv/bin/python -m pytest -q
printf '\nInstallation complete. Run launch.command to open the interface.\n'
printf 'Optional deep mode: .venv/bin/python -m pip install -e ".[deep]"\n'
