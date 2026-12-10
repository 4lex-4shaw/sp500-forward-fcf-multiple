"""Quarter-end closing prices, unadjusted for later splits.

From 2021-12-31 on: Massive (formerly Polygon.io) US stocks day-aggregate flat files, which hold the
unadjusted close of every ticker that traded that day, delisted ones included. Credentials are read
from MASSIVE_ENV (default /home/box/secrets/massive.env) with keys MASSIVE_S3_ACCESS_KEY_ID,
MASSIVE_S3_SECRET_ACCESS_KEY, MASSIVE_S3_ENDPOINT and MASSIVE_S3_BUCKET.
Before 2021-12-31: Yahoo Finance daily history through yfinance. Yahoo's Close is split adjusted, so the
script multiplies it by every split after the date to recover the price that traded that day.
Yahoo does not serve most delisted tickers. Where Yahoo has no close, the script uses the FINSABER
reproduction dataset (huggingface.co/datasets/finsaber-team/FINSABER-reproduce,
data/price/all_sp500_prices_2000_2024_delisted_include.csv, Apache-2.0), daily prices for 1,017 past and
present S&P 500 symbols from 2000 to 2024 that include delisted companies. Its "close" column is the price
that traded that day except where a later spin-off was adjusted into the history (for example T and J).
It is used only for quarter-ends inside a company's own membership spell, and s05 checks every resulting
market cap against the company's own dei:EntityPublicFloat.
Tiingo (src/s04c_tiingo.py) supplies closes for the members that still have none before 2022, and for removed
companies whose Yahoo prices failed the public float check; where cache/tiingo/resolved.json resolves a
company and symbol to a Tiingo permaTicker, its close takes priority before 2022.
Extra share-class symbols listed in data/sources/share_class_conversions.csv (own_symbol column) are priced
the same way as company|cls|SYMBOL rows.
Output: data/derived/prices.csv (cached in cache/), data/derived/splits.csv
"""
import csv, gzip, io, json, os, time, datetime as dt
from collections import defaultdict
from config import DERIVED, CACHE, quarter_ends

MASSIVE_FROM = "2021-12-31"


def massive_client():
    import boto3
    from botocore.config import Config
    env = {}
    for l in open(os.environ.get("MASSIVE_ENV", "/home/box/secrets/massive.env")):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    c = boto3.client("s3", endpoint_url=env.get("MASSIVE_S3_ENDPOINT"),
                     aws_access_key_id=env.get("MASSIVE_S3_ACCESS_KEY_ID"),
                     aws_secret_access_key=env.get("MASSIVE_S3_SECRET_ACCESS_KEY"),
                     config=Config(signature_version="s3v4", retries={"max_attempts": 5}))
    return c, env.get("MASSIVE_S3_BUCKET", "flatfiles")


def massive_day(c, b, date):
    """Return {ticker: close} for the last trading day on or before date, and that day."""
    d = dt.date.fromisoformat(date)
    for back in range(10):
        day = (d - dt.timedelta(days=back)).isoformat()
        cf = CACHE / "massive" / f"{day}.csv.gz"
        if not cf.exists():
            try:
                o = c.get_object(Bucket=b, Key=f"us_stocks_sip/day_aggs_v1/{day[:4]}/{day[5:7]}/{day}.csv.gz")
                cf.parent.mkdir(parents=True, exist_ok=True)
                cf.write_bytes(o["Body"].read())
            except Exception as e:
                if "NoSuchKey" in str(e) or "404" in str(e):
                    continue
                if "403" in str(e):
                    continue
                raise
        out = {}
        for r in csv.DictReader(io.StringIO(gzip.decompress(cf.read_bytes()).decode())):
            out[r["ticker"]] = float(r["close"])
        return out, day
    return {}, None


FINSABER_URL = ("https://huggingface.co/datasets/finsaber-team/FINSABER-reproduce/resolve/main/"
                "data/price/all_sp500_prices_2000_2024_delisted_include.csv")


def finsaber_load():
    """{symbol: {date: close}} for trading days on or after the 20th of each quarter-end month, cached in
    cache/finsaber/qend_close.json (the 265 MB source file is downloaded once to cache/finsaber/)."""
    import urllib.request
    d = CACHE / "finsaber"; d.mkdir(parents=True, exist_ok=True)
    out = d / "qend_close.json"
    if out.exists():
        return json.load(open(out))
    src = d / "all_sp500_prices_2000_2024_delisted_include.csv"
    if not src.exists():
        urllib.request.urlretrieve(FINSABER_URL, src)
    res = defaultdict(dict)
    with open(src) as f:
        for r in csv.DictReader(f):
            dd = r["date"][:10]
            if dd[5:7] in ("03", "06", "09", "12") and dd[8:10] >= "20" and r["close"]:
                res[r["symbol"]][dd] = float(r["close"])
    json.dump(res, open(out, "w"))
    return res


def finsaber_close(fin, t, d):
    lo = (dt.date.fromisoformat(d) - dt.timedelta(days=7)).isoformat()
    for s in (t, t.replace(".", "-"), t.replace(".", ""), t.replace("-", ".")):
        h = fin.get(s)
        if h:
            days = [x for x in h if lo <= x <= d]
            if days:
                return max(days), h[max(days)], s
    return None


def main():
    mem = list(csv.DictReader(open(DERIVED / "membership.csv")))
    comps = {r["company"]: r for r in csv.DictReader(open(DERIVED / "companies.csv"))}
    qends = [q for q in quarter_ends((2009, 4), (2026, 3))]
    need = defaultdict(set)  # date -> set of (company, symbol)
    for r in mem:
        if r["company"] and r["quarter"] >= "2009Q4" and r["quarter"] <= "2026Q3":
            need[r["quarter_end"]].add((r["company"], r["index_ticker"]))
    # extra share-class symbols (data/sources/price_class_overrides.csv)
    from config import SOURCES
    ovp = SOURCES / "price_class_overrides.csv"
    if ovp.exists():
        for o in csv.DictReader(open(ovp)):
            for d in list(need):
                if any(c == o["company"] for c, _ in need[d]):
                    need[d].add((o["company"] + "|alt", o["alt_symbol"]))
    conv = SOURCES / "share_class_conversions.csv"
    if conv.exists():
        for o in csv.DictReader(open(conv)):
            if not o["own_symbol"]:
                continue
            for d in list(need):
                if any(c == o["company"] for c, _ in need[d]) and (o["valid_from"] or "0") <= d <= (o["valid_to"] or "9"):
                    need[d].add((o["company"] + "|cls|" + o["own_symbol"], o["own_symbol"]))
    # current snapshot: every current-model company at the latest trading day
    today = dt.date.today().isoformat()
    cur = [(k, k) for k, v in comps.items() if v["current_model"] == "1"]
    if conv.exists():
        cur += sorted({(o["company"] + "|cls|" + o["own_symbol"], o["own_symbol"]) for o in csv.DictReader(open(conv))
                       if o["own_symbol"] and not o["valid_to"] and o["company"] in comps})
    rows = []
    c, b = massive_client()
    for date in sorted(d for d in need if d >= MASSIVE_FROM) + [today]:
        px, day = massive_day(c, b, date)
        items = need[date] if date != today else cur
        for comp, sym in sorted(items):
            p = px.get(sym)
            if p is None and date == today and comp != sym:
                p = px.get(comp)
            rows.append({"date": date if date != today else "latest", "trade_date": day, "company": comp, "symbol": sym,
                         "close_unadjusted": p if p is not None else "", "source": "massive_day_aggs" if p is not None else "missing"})
        print(date, day, len(items), sum(1 for x in items if px.get(x[1]) is not None), flush=True)

    # Yahoo for earlier quarter-ends
    import yfinance as yf
    ycache = CACHE / "yahoo"; ycache.mkdir(parents=True, exist_ok=True)
    early = sorted(d for d in need if d < MASSIVE_FROM)
    syms = defaultdict(set)
    for d in early:
        for comp, t in need[d]:
            ysym = comp if comps.get(comp, {}).get("current_model") == "1" else t
            syms[ysym.replace(".", "-")].add(comp)
    split_rows = []
    hist = {}
    for i, s in enumerate(sorted(syms)):
        cf = ycache / f"{s}.json"
        if not cf.exists():
            try:
                tk = yf.Ticker(s)
                h = tk.history(start="2009-09-01", end="2022-01-15", auto_adjust=False, actions=True)
                spl = tk.splits
                data = {"close": {str(k.date()): float(v) for k, v in h["Close"].items()} if len(h) else {},
                        "splits": {str(k.date()): float(v) for k, v in spl.items()} if spl is not None and len(spl) else {}}
            except Exception as e:
                data = {"close": {}, "splits": {}, "error": str(e)[:200]}
            json.dump(data, open(cf, "w"))
            time.sleep(0.3)
        hist[s] = json.load(open(cf))
        if i % 100 == 0:
            print("yahoo", i, s, flush=True)
    for s, h in hist.items():
        for d, r in h["splits"].items():
            split_rows.append({"symbol": s, "date": d, "ratio": r})
    fin = finsaber_load()
    tres_p = CACHE / "tiingo" / "resolved.json"
    tres = json.load(open(tres_p)) if tres_p.exists() else {}
    tpx = {}
    for k, v in tres.items():
        pp = CACHE / "tiingo" / "prices" / f"{v['permaTicker']}.json" if v.get("permaTicker") else None
        if pp and pp.exists():
            tpx[k] = {r["date"][:10]: float(r["close"]) for r in (json.load(open(pp)) or [])}
    for d in early:
        for comp, t in sorted(need[d]):
            ysym0 = (comp if comps.get(comp, {}).get("current_model") == "1" else t).replace(".", "-")
            tk = tpx.get(f"{comp}|{ysym0}") or tpx.get(f"{comp}|{t}")
            if tk:
                lo = (dt.date.fromisoformat(d) - dt.timedelta(days=7)).isoformat()
                tds = [x for x in tk if lo <= x <= d]
                if tds:
                    rows.append({"date": d, "trade_date": max(tds), "company": comp, "symbol": t, "close_unadjusted": tk[max(tds)], "source": "tiingo"})
                    continue
            ysym = (comp if comps.get(comp, {}).get("current_model") == "1" else t).replace(".", "-")
            h = hist.get(ysym, {"close": {}, "splits": {}})
            days = [x for x in h["close"] if x <= d and x >= (dt.date.fromisoformat(d) - dt.timedelta(days=7)).isoformat()]
            if not days:
                fs = finsaber_close(fin, t, d)
                if fs:
                    rows.append({"date": d, "trade_date": fs[0], "company": comp, "symbol": fs[2], "close_unadjusted": fs[1], "source": "finsaber"})
                else:
                    rows.append({"date": d, "trade_date": "", "company": comp, "symbol": ysym, "close_unadjusted": "", "source": "missing"})
                continue
            day = max(days)
            f = 1.0
            for sd, r in h["splits"].items():
                if sd > day and r > 0:
                    f *= r
            rows.append({"date": d, "trade_date": day, "company": comp, "symbol": ysym,
                         "close_unadjusted": h["close"][day] * f, "source": "yahoo_split_unadjusted"})
    with open(DERIVED / "prices.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with open(DERIVED / "splits.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["symbol", "date", "ratio"]); w.writeheader(); w.writerows(split_rows)
    print("DONE", len(rows), "missing", sum(1 for r in rows if r["source"] == "missing"), flush=True)


if __name__ == "__main__":
    main()
