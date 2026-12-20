#!/usr/bin/env bash
# One command: fresh venv, tests, experiments, figures and REPORT.md.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
if [ ! -x .venv/bin/python ]; then
  "$PY" -m venv .venv
fi
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python run_experiments.py "$@"
.venv/bin/python make_figures.py
