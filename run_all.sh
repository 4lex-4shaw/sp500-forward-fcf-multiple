#!/usr/bin/env bash
# Rebuilds every derived file, output and chart from the sources.
# Needs: the local model pipeline at $SP500_ANALYST (default /workspace/sp500-analyst),
# Massive flat-file credentials at $MASSIVE_ENV (default /home/box/secrets/massive.env),
# internet access to data.sec.gov, sec.gov, huggingface.co and Yahoo Finance.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p cache
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt; }
PY=../.venv/bin/python
cd src
$PY s00_removals.py
$PY s01_membership.py
$PY s02_fundamentals.py > ../cache/s02.log
$PY s03_sec_shares.py
$PY s03a_submissions.py
$PY s03c_cover_classes.py
$PY s03d_visa_rates.py
$PY s03e_cover_parse.py
$PY s04c_tiingo.py
$PY s04_prices.py
$PY s04d_massive_daily.py
$PY s04b_splits.py
$PY s05_caps.py
$PY s06_compute.py > /dev/null
$PY s06b_daily.py
$PY s07_validate_chart.py
$PY s07b_removal_coverage.py
$PY s08_report.py
