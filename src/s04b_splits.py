"""Full split history (to today) for every priced symbol, from Yahoo Finance through yfinance, cached in
cache/yahoo_splits/. s04 keeps only splits inside its pre-2022 Yahoo price window, and s05 needs later splits to
restate a share count filed before a split to a quarter-end after it. Appends to data/derived/splits.csv.
"""
import csv, json, time
from config import DERIVED, CACHE


def main():
    import yfinance as yf
    out = CACHE / "yahoo_splits"; out.mkdir(parents=True, exist_ok=True)
    syms = set()
    for r in csv.DictReader(open(DERIVED / "prices.csv")):
        if "|" in r["company"]:
            continue
        syms.add(r["company"].replace(".", "-").split("_")[0] if r["date"] == "latest" else r["symbol"].replace(".", "-"))
        syms.add(r["company"].replace(".", "-"))
    rows = {(r["symbol"], r["date"]): r for r in csv.DictReader(open(DERIVED / "splits.csv"))}
    for i, s in enumerate(sorted(syms)):
        p = out / f"{s}.json"
        if not p.exists():
            try:
                spl = yf.Ticker(s).splits
                d = {str(k.date()): float(v) for k, v in spl.items()} if spl is not None and len(spl) else {}
            except Exception as e:
                d = {}
            json.dump(d, open(p, "w")); time.sleep(0.2)
        for dd, r in json.load(open(p)).items():
            if dd >= "2021-12-01":
                rows.setdefault((s, dd), {"symbol": s, "date": dd, "ratio": r})
    with open(DERIVED / "splits.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["symbol", "date", "ratio"]); w.writeheader(); w.writerows(sorted(rows.values(), key=lambda r: (r["symbol"], r["date"])))
    print("symbols", len(syms), "split rows", len(rows))


if __name__ == "__main__":
    main()
