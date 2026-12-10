"""Share counts and public float from SEC XBRL company facts (https://data.sec.gov/api/xbrl/companyfacts/).

For every registrant in data/derived/companies.csv this keeps:
  dei:EntityCommonStockSharesOutstanding   cover-page shares outstanding, as of the cover date (never restated)
  dei:EntityPublicFloat                    aggregate market value held by non-affiliates (annual, used for validation)
  us-gaap:WeightedAverageNumberOfSharesOutstandingBasic, 3-month periods, value from the first filing that reported it
The extracted facts are cached per CIK in cache/companyfacts/ so the script resumes after an interruption.
Output: data/derived/sec_shares.csv
"""
import csv, json, gzip, time, datetime as dt, urllib.request, urllib.error
from config import DERIVED, CACHE, SEC_UA

OUT = CACHE / "companyfacts"


def fetch(cik):
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json"
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": SEC_UA, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    b = gzip.decompress(b)
                return json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 + 3 * attempt)
        except Exception:
            time.sleep(2 + 3 * attempt)
    raise RuntimeError(f"failed {url}")


def extract(j):
    f = j.get("facts", {}) if j else {}
    out = {"so": [], "pf": [], "wb": []}
    for u, xs in f.get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).items():
        for x in xs:
            out["so"].append([x["end"], x["val"], x.get("filed"), x.get("form"), x.get("accn")])
    for u, xs in f.get("dei", {}).get("EntityPublicFloat", {}).get("units", {}).items():
        if u == "USD":
            for x in xs:
                out["pf"].append([x["end"], x["val"], x.get("filed"), x.get("form")])
    first = {}
    for u, xs in f.get("us-gaap", {}).get("WeightedAverageNumberOfSharesOutstandingBasic", {}).get("units", {}).items():
        for x in xs:
            if not x.get("start"):
                continue
            days = (dt.date.fromisoformat(x["end"]) - dt.date.fromisoformat(x["start"])).days
            if not 80 <= days <= 100:
                continue
            k = x["end"]
            if k not in first or (x.get("filed") or "") < (first[k][2] or ""):
                first[k] = [x["end"], x["val"], x.get("filed"), x.get("form"), x.get("accn")]
    out["wb"] = sorted(first.values())
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ciks = sorted({int(c) for r in csv.DictReader(open(DERIVED / "companies.csv")) for c in (r["ciks"] or r["cik"]).split(";") if c})
    todo = [c for c in ciks if not (OUT / f"{c}.json").exists()]
    print("ciks", len(ciks), "to fetch", len(todo), flush=True)
    for i, c in enumerate(todo):
        t0 = time.time()
        j = fetch(c)
        json.dump(extract(j), open(OUT / f"{c}.json", "w"))
        if i % 50 == 0:
            print(i, c, flush=True)
        time.sleep(max(0, 0.15 - (time.time() - t0)))
    rows = []
    for c in ciks:
        e = json.load(open(OUT / f"{c}.json"))
        for kind, key in (("shares_outstanding", "so"), ("public_float", "pf"), ("weighted_basic", "wb")):
            for x in e[key]:
                rows.append({"cik": c, "kind": kind, "date": x[0], "value": x[1], "filed": x[2], "form": x[3]})
    with open(DERIVED / "sec_shares.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("DONE rows", len(rows), flush=True)


if __name__ == "__main__":
    main()
