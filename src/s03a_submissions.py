"""EDGAR filing index per registrant (https://data.sec.gov/submissions/), cached in cache/submissions/{cik}.json as
[accession, form, filing date, report date, isXBRL] rows for every 10-K/10-Q (and amendments).
Used for the filing date of each long-history share count and for the cover-page share classes (s03c).
"""
import csv, gzip, json, time, urllib.request, urllib.error
from config import DERIVED, CACHE, SEC_UA

OUT = CACHE / "submissions"
FORMS = ("10-K", "10-K405", "10-Q", "10-K/A", "10-Q/A", "10-KT", "10-QT", "20-F", "40-F")


def get(url):
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": SEC_UA, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
                return json.loads(gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 + 4 * attempt)
        except Exception:
            time.sleep(2 + 4 * attempt)
    raise RuntimeError(url)


def rows_of(b):
    return [[a, f, fd, rd, x] for a, f, fd, rd, x in zip(b["accessionNumber"], b["form"], b["filingDate"], b.get("reportDate", [""] * len(b["form"])),
                                                          b.get("isXBRL", [0] * len(b["form"]))) if f in FORMS]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ciks = {int(c) for r in csv.DictReader(open(DERIVED / "companies.csv")) for c in (r["ciks"] or r["cik"]).split(";") if c}
    ciks |= {int(r["cik"]) for r in csv.DictReader(open(DERIVED / "membership.csv")) if r["cik"]}
    todo = sorted(c for c in ciks if not (OUT / f"{c}.json").exists())
    print("ciks", len(ciks), "to fetch", len(todo), flush=True)
    for i, c in enumerate(todo):
        d = get(f"https://data.sec.gov/submissions/CIK{c:010d}.json")
        rows = []
        if d:
            rows = rows_of(d["filings"]["recent"])
            for f in d["filings"].get("files", []):
                time.sleep(0.12)
                b = get("https://data.sec.gov/submissions/" + f["name"])
                if b:
                    rows += rows_of(b)
        json.dump({"name": d.get("name") if d else None, "filings": sorted(rows, key=lambda r: r[2])}, open(OUT / f"{c}.json", "w"))
        if i % 100 == 0:
            print(i, c, len(rows), flush=True)
        time.sleep(0.12)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
