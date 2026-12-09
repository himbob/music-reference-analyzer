#!/bin/bash
# Localhost-only UI. Nice is a scheduling preference, not a CPU cap.
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then echo 'Run ./install.command first.'; exit 1; fi
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
printf 'Open http://127.0.0.1:8501 in your browser. Stop with Control-C.\n'
exec nice -n 10 .venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
