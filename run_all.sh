#!/usr/bin/env bash
# Rebuilds every derived file, output and chart from the sources.
# Needs: the local model pipeline at $SP500_ANALYST (default /workspace/sp500-analyst),
# Massive flat-file credentials at $MASSIVE_ENV (default /home/box/secrets/massive.env),
# internet access to data.sec.gov and Yahoo Finance.
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt; }
PY=../.venv/bin/python
cd src
$PY s01_membership.py
$PY s02_fundamentals.py > ../cache/s02.log
$PY s03_sec_shares.py
$PY s04_prices.py
$PY s05_caps.py
$PY s06_compute.py > /dev/null
$PY s07_validate_chart.py
$PY s08_report.py
