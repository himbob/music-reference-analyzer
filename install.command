#!/bin/bash
# Install an isolated Python environment without touching existing DAW files.
set -euo pipefail
cd "$(dirname "$0")"
if [[ -z "${PYTHON:-}" ]]; then
  for candidate in python3.12 python3.11 python3.13 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; sys.exit(not ((3,10)<=sys.version_info[:2]<(3,14)))' 2>/dev/null; then
      PYTHON="$candidate"
      break
    fi
  done
  if [[ -z "${PYTHON:-}" ]]; then
    echo 'Python 3.10–3.13 required. Install Python 3.12, then run this installer again.' >&2
    exit 1
  fi
fi
printf 'Using %s\n' "$("$PYTHON" --version)"
"$PYTHON" -c 'import sys; assert (3,10)<=sys.version_info[:2]<(3,14), "Python 3.10–3.13 required (3.11 or 3.12 recommended)"'
"$PYTHON" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[ui,test]'
.venv/bin/python -m pytest -q
printf '\nInstallation complete. Run launch.command to open the interface.\n'
printf 'Optional deep mode: .venv/bin/python -m pip install -e ".[deep]"\n'
