"""Shared paths and constants. Override paths with environment variables."""
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "data"
SOURCES = DATA / "sources"
DERIVED = DATA / "derived"
OUTPUTS = REPO / "outputs"
CACHE = Path(os.environ.get("FCF_CACHE", REPO / "cache"))

# Local copy of the 3-statement model pipeline (per-company long history JSON and model workbooks).
ANALYST = Path(os.environ.get("SP500_ANALYST", "/workspace/sp500-analyst"))
LH_DIR = ANALYST / "longhist" / "data" / "lh"
HIST_DIR = ANALYST / "hist"
MODELS_DIR = ANALYST

SEC_UA = os.environ.get("SEC_USER_AGENT", "sp500-forward-fcf-multiple research fv5z2nvm@mail.grokbot.com")

FIRST_Q = (2009, 4)   # first quarter-end that needs a market cap (2010 Q1 needs FCF from 2010 Q2)
START_SERIES = (2010, 1)


def quarter_ends(start=(2009, 1), end=(2026, 4)):
    out = []
    y, q = start
    while (y, q) <= end:
        m = q * 3
        d = {3: 31, 6: 30, 9: 30, 12: 31}[m]
        out.append((f"{y}Q{q}", f"{y}-{m:02d}-{d:02d}"))
        q += 1
        if q == 5:
            y, q = y + 1, 1
    return out


def cal_quarter(period_end: str) -> str:
    """Calendar quarter that holds most of a fiscal quarter: the quarter of (period end minus 45 days)."""
    import datetime as dt
    d = dt.date.fromisoformat(period_end[:10]) - dt.timedelta(days=45)
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def q_add(cq: str, n: int) -> str:
    y, q = int(cq[:4]), int(cq[5])
    i = y * 4 + (q - 1) + n
    return f"{i // 4}Q{i % 4 + 1}"
