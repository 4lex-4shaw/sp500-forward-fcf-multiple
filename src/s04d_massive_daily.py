"""Every trading day's Massive (formerly Polygon.io) US stocks day-aggregate flat file from 2021-12-31 to the latest
close, cached in cache/massive/, for the daily member-level market caps (s06c). Days without a file (weekends,
holidays) are skipped. Credentials as in s04_prices.py.
"""
import datetime as dt, sys
from concurrent.futures import ThreadPoolExecutor
from config import CACHE
from s04_prices import massive_client


def main():
    c, b = massive_client()
    d0, d1 = dt.date(2021, 12, 31), dt.date.today()
    days = [(d0 + dt.timedelta(days=i)).isoformat() for i in range((d1 - d0).days + 1)]
    days = [d for d in days if dt.date.fromisoformat(d).weekday() < 5]

    def one(day):
        cf = CACHE / "massive" / f"{day}.csv.gz"
        if cf.exists():
            return "cached"
        try:
            o = c.get_object(Bucket=b, Key=f"us_stocks_sip/day_aggs_v1/{day[:4]}/{day[5:7]}/{day}.csv.gz")
            cf.parent.mkdir(parents=True, exist_ok=True)
            cf.write_bytes(o["Body"].read())
            return "fetched"
        except Exception as e:
            return "none" if ("NoSuchKey" in str(e) or "404" in str(e)) else "error " + str(e)[:80]

    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, days))
    from collections import Counter
    print(Counter(r.split(" ")[0] for r in res), [r for r in res if r.startswith("error")][:3])


if __name__ == "__main__":
    main()
