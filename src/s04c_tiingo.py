"""Tiingo end-of-day prices for members that have no Yahoo or FINSABER close before 2022 (and for removed
companies whose Yahoo prices failed the public float check in s05).

The API token is read from TIINGO_TOKEN_FILE (default /workspace/.secrets/tiingo_token.txt) and sent in an
Authorization header; it is never printed or written anywhere else.
Delisted names often share a ticker with a later company, so each ticker is resolved with Tiingo's search endpoint
(includeDelisted=true): exact ticker matches of asset type Stock, ranked by word overlap between Tiingo's name and
the SEC registrant name, inactive listings first. Prices are requested by Tiingo permaTicker for 2009-09-01 to
2022-01-15, and a candidate is kept only if it has closes in at least half of the company's member quarter-end
windows. Tiingo's close is the unadjusted traded close.
Free-tier limits (about 50 requests per hour): the script spaces requests 75 seconds apart, waits 30 minutes after an
HTTP 429, and caches every response under cache/tiingo/, so a rerun makes no repeat requests.
Output: cache/tiingo/resolved.json (company|symbol -> permaTicker, Tiingo name, status)
"""
import csv, json, os, re, time, urllib.request, urllib.error, urllib.parse, datetime as dt
from collections import defaultdict
from config import DERIVED, CACHE

T = CACHE / "tiingo"
GAP = 75.0
STATE = T / "requests.json"


def token():
    return open(os.environ.get("TIINGO_TOKEN_FILE", "/workspace/.secrets/tiingo_token.txt")).read().strip()


def get(url):
    st = json.load(open(STATE)) if STATE.exists() else {"last": 0, "n": 0}
    while True:
        wait = st["last"] + GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        st["last"] = time.time(); st["n"] += 1
        json.dump(st, open(STATE, "w"))
        req = urllib.request.Request(url, headers={"Authorization": "Token " + token(), "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                print("429, waiting 30 minutes", flush=True); time.sleep(1800); continue
            if e.code == 404:
                return None
            body = e.read()[:200]
            print("HTTP", e.code, body, flush=True); time.sleep(120); continue
        except Exception as e:
            print("error", repr(e)[:120], flush=True); time.sleep(120)


def cached(path, url):
    if path.exists():
        return json.load(open(path))
    j = get(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    json.dump(j, open(path, "w"))
    return j


def words(s):
    return {w for w in re.sub(r"[^a-z0-9 ]", " ", (s or "").lower()).split() if w not in ("inc", "corp", "corporation", "co", "company", "the", "ltd", "plc", "holdings", "group", "class", "common", "stock", "new", "de", "del")}


def targets():
    out = defaultdict(set)
    for r in csv.DictReader(open(DERIVED / "prices.csv")):
        if r["source"] == "missing" and r["date"] != "latest" and r["date"] < "2022-01-01" and "|" not in r["company"]:
            out[(r["company"], r["symbol"])].add(r["date"])
    capsp = DERIVED / "caps.csv"
    if capsp.exists():
        for r in csv.DictReader(open(capsp)):
            if "yahoo price dropped" in r["note"] and r["date"] < "2022-01-01":
                out[(r["company"], r["symbol"])].add(r["date"])
    return out


def main():
    names = {r["company"]: r["name"] for r in csv.DictReader(open(DERIVED / "companies.csv"))}
    res_p = T / "resolved.json"
    res = json.load(open(res_p)) if res_p.exists() else {}
    tg = targets()
    print("targets", len(tg), flush=True)
    for (comp, sym), dates in sorted(tg.items()):
        key = f"{comp}|{sym}"
        if key in res:
            continue
        tsym = sym.replace(".", "-")
        cands = []
        for q in sorted({tsym, comp.split("_")[0].replace(".", "-")}):
            j = cached(T / "search" / f"{q}.json", "https://api.tiingo.com/tiingo/utilities/search?" + urllib.parse.urlencode({"query": q, "includeDelisted": "true", "limit": 50}))
            for x in j or []:
                if (x.get("ticker") or "").upper() == q.upper() and x.get("assetType") == "Stock" and (x.get("countryCode") in (None, "US")) and x["permaTicker"] not in [c["permaTicker"] for c in cands]:
                    cands.append(x)
        w = words(names.get(comp))
        cands.sort(key=lambda x: (-len(w & words(x.get("name"))), x.get("isActive", True)))
        chosen = None
        for x in cands[:3]:
            p = cached(T / "prices" / f"{x['permaTicker']}.json",
                       f"https://api.tiingo.com/tiingo/daily/{x['permaTicker']}/prices?startDate=2009-09-01&endDate=2022-01-15")
            days = {r["date"][:10] for r in (p or [])}
            hit = sum(1 for d in dates if any((dt.date.fromisoformat(d) - dt.timedelta(days=k)).isoformat() in days for k in range(8)))
            if hit >= max(1, len(dates) / 2):
                chosen = x; break
        res[key] = {"permaTicker": chosen["permaTicker"] if chosen else None, "tiingo_name": chosen.get("name") if chosen else None,
                    "sec_name": names.get(comp), "candidates": [(c["permaTicker"], c.get("name"), c.get("isActive")) for c in cands[:5]],
                    "member_quarter_ends": len(dates), "status": "covered" if chosen else "not found"}
        json.dump(res, open(res_p, "w"), indent=1)
        print(key, res[key]["status"], res[key]["tiingo_name"], flush=True)
    print("DONE", sum(1 for v in res.values() if v["permaTicker"]), "of", len(res), flush=True)


if __name__ == "__main__":
    main()
