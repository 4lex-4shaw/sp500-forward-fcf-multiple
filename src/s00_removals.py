"""Every S&P 500 removal since 2009-01-01, cross-checked across two dated sources.

Sources:
  data/sources/fja05680_components_updated_*.csv  dated component lists (github.com/fja05680/sp500); a removal is a ticker
                                                  present in one list and absent from the next, dated by the later list
  data/sources/pitindex_sp500_changes_*.csv       dated adds and removes parsed from Wikipedia's "Selected changes" table
                                                  (pitindex); its "reconciliation" rows are the builder's own and are skipped
  data/sources/removed_since_2000.json            removal events resolved to SEC registrants (CIK) with the basis for each
  data/sources/removal_cik_overrides.csv          CIKs for the removals that file could not resolve, each checked against
                                                  EDGAR's company-name file and the filer's 10-K/10-Q dates
Output: data/derived/removals_since_2009.csv with one row per removal event, its category, CIK, and whether
the other source records the same removal within 10 days, or within 150 days for a ticker change
(the two sources date some renames weeks apart), directly or through a ticker rename.
"""
import csv, glob, json, datetime as dt
from collections import defaultdict
from config import SOURCES, DERIVED

D = dt.date.fromisoformat
START = "2009-01-01"


def one(pattern):
    return sorted(glob.glob(str(SOURCES / pattern)))[-1]


def main():
    snaps = [(r["date"], set(r["tickers"].split(","))) for r in csv.DictReader(open(one("fja05680_components_updated_*.csv")))]
    fja_end = snaps[-1][0]
    fja = []
    for (d0, a), (d1, b) in zip(snaps, snaps[1:]):
        if d1 >= START:
            fja += [(d1, t, sorted(b - a)) for t in sorted(a - b)]
    pit = [r for r in csv.DictReader(open(one("pitindex_sp500_changes_*.csv"))) if not r["reason"].startswith("reconciliation")]
    pit_rem = [r for r in pit if r["action"] == "removed" and r["date"] >= START]
    pit_add = defaultdict(list)
    for r in pit:
        if r["action"] == "added":
            pit_add[r["date"]].append(r["ticker"])
    renames = defaultdict(set)
    for r in csv.DictReader(open(one("pitindex_ticker_renames_*.csv"))):
        renames[r["old_ticker"]].add(r["new_ticker"]); renames[r["new_ticker"]].add(r["old_ticker"])
    events = [dict(date=d, ticker=t, source="fja05680", added_same_day=";".join(add), name="", reason="") for d, t, add in fja]
    events += [dict(date=r["date"], ticker=r["ticker"], source="pitindex (after the fja05680 file ends)", added_same_day=";".join(pit_add[r["date"]]),
                    name=r["name"], reason=r["reason"]) for r in pit_rem if r["date"] > fja_end]
    rem = json.load(open(SOURCES / "removed_since_2000.json"))
    info = {}
    for c in rem["companies"]:
        for e in c["events"]:
            info[(e["ticker"], e["date"])] = dict(category="company removed", cik=c["cik"], sec_name=c["name"], cik_basis=c["cik_basis"],
                                                  reason=c.get("removal_reason") or "")
    for e in rem["excluded"]:
        info[(e["ticker"], e["date"])] = dict(category="ticker change, registrant stayed in the index", cik=e.get("cik") or "", sec_name="",
                                              cik_basis=e.get("why") or "", reason=e.get("reason") or "")
    for u in rem["unresolved"]:
        info.setdefault((u["ticker"], u["date"]), dict(category="company removed", cik="", sec_name="", cik_basis="unresolved", reason=u.get("reason") or ""))
    for r in csv.DictReader(open(SOURCES / "removal_cik_overrides.csv")):
        k = (r["removal_ticker"], r["removal_date"])
        cur = info.get(k, {})
        cat = cur.get("category") or "company removed"
        if "current member" in r["basis"]:
            cat = "registrant is a current member under another ticker"
        elif "registrant replaced" in r["basis"]:
            cat = "ticker change with a new registrant (old registrant left the index)"
        info[k] = dict(category=cat, cik=int(r["cik"]), sec_name=cur.get("sec_name", ""), cik_basis=r["basis"], reason=cur.get("reason", ""))
    out = []
    for e in sorted(events, key=lambda e: (e["date"], e["ticker"])):
        k = (e["ticker"], e["date"])
        i = info.get(k, dict(category="not classified", cik="", sec_name="", cik_basis="", reason=""))
        names = {e["ticker"]} | renames[e["ticker"]]
        tol = 150 if i["category"].startswith("ticker change") else 10  # the two sources date some renames weeks apart
        near = [r for r in pit_rem if r["ticker"] in names and abs((D(r["date"]) - D(e["date"])).days) <= tol]
        fja_near = [x for x in fja if x[1] in names and abs((D(x[0]) - D(e["date"])).days) <= 10]
        out.append({"removal_date": e["date"], "ticker": e["ticker"], "category": i["category"], "cik": i["cik"], "sec_name": i["sec_name"],
                    "name_in_wikipedia": (near[0]["name"] if near else e["name"]), "reason": i["reason"] or (near[0]["reason"] if near else e["reason"]),
                    "added_same_day": e["added_same_day"], "source": e["source"],
                    "in_fja05680": int(bool(fja_near)) if e["date"] <= fja_end else "",
                    "in_wikipedia_changes": int(bool(near)), "wikipedia_date": near[0]["date"] if near else "", "cik_basis": i["cik_basis"]})
    # removals in the Wikipedia table that fja05680 does not show (inside fja05680's date range)
    extra = []
    for r in pit_rem:
        if r["date"] > fja_end:
            continue
        names = {r["ticker"]} | renames[r["ticker"]]
        if not any(x[1] in names and abs((D(x[0]) - D(r["date"])).days) <= (150 if info.get((x[1], x[0]), {}).get("category", "").startswith("ticker change") else 10) for x in fja):
            extra.append({"removal_date": r["date"], "ticker": r["ticker"], "category": "only in the Wikipedia changes table", "cik": "", "sec_name": "",
                          "name_in_wikipedia": r["name"], "reason": r["reason"], "added_same_day": ";".join(pit_add[r["date"]]), "source": "pitindex",
                          "in_fja05680": 0, "in_wikipedia_changes": 1, "wikipedia_date": r["date"], "cik_basis": ""})
    out += extra
    DERIVED.mkdir(parents=True, exist_ok=True)
    with open(DERIVED / "removals_since_2009.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    cats = defaultdict(int)
    for r in out:
        cats[r["category"]] += 1
    m = [r for r in out if r["source"] == "fja05680"]
    print("events", len(out), dict(cats))
    print("fja05680 events", len(m), "also in the Wikipedia table within 10 days", sum(r["in_wikipedia_changes"] for r in m))
    print("after fja05680 end", sum(1 for r in out if r["source"].startswith("pitindex (")), "Wikipedia-only", len(extra), [(r["removal_date"], r["ticker"]) for r in extra][:20])
    print("no CIK", [(r["removal_date"], r["ticker"]) for r in out if not r["cik"]])
    print("not in Wikipedia", [(r["removal_date"], r["ticker"]) for r in m if not r["in_wikipedia_changes"]][:40])


if __name__ == "__main__":
    main()
