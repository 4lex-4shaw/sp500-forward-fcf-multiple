"""Quarter-end S&P 500 membership, mapped to SEC registrants (CIK) and to the local long-history files.

Sources:
  data/sources/fja05680_components_updated_*.csv  dated component lists from github.com/fja05680/sp500 (through 2026-08-18)
  data/sources/pitindex_sp500_changes_*.csv       dated adds/removes from Wikipedia's S&P 500 changes table (used after 2026-08-18)
  data/sources/pitindex_ticker_renames_*.csv      ticker renames
  data/sources/ticker_aliases.csv                 share-class and rename aliases not in the file above
  data/sources/removed_since_2000.json            removal events resolved to SEC CIKs
  data/sources/removal_cik_overrides.csv          CIKs for removals the file above leaves unresolved, and for ticker changes
                                                  where a new registrant replaced the old one (PARA, MYL, WRK)
Output: data/derived/membership.csv
"""
import csv, json, glob, gzip, os, sys
from collections import defaultdict
from config import SOURCES, DERIVED, LH_DIR, HIST_DIR, quarter_ends


def one(pattern):
    f = sorted(glob.glob(str(SOURCES / pattern)))
    assert f, pattern
    return f[-1]


def main():
    rows = list(csv.DictReader(open(one("fja05680_components_updated_*.csv"))))
    snaps = [(r["date"], set(r["tickers"].split(","))) for r in rows]
    fja_end = snaps[-1][0]
    # Apply dated changes after the fja05680 file ends (skip the builder's own reconciliation rows).
    events = [r for r in csv.DictReader(open(one("pitindex_sp500_changes_*.csv")))
              if r["date"] > fja_end and not r["reason"].startswith("reconciliation")]
    events.sort(key=lambda r: r["date"])
    cur = set(snaps[-1][1])
    for d in sorted(set(r["date"] for r in events)):
        for r in events:
            if r["date"] == d:
                (cur.discard if r["action"] == "removed" else cur.add)(r["ticker"])
        snaps.append((d, set(cur)))
    snaps = [s for s in snaps if s[0] >= "2008-01-01"]

    def members_at(date):
        s = None
        for d, t in snaps:
            if d <= date:
                s = t
            else:
                break
        return s

    # Registrant tables
    lh_by_cik = defaultdict(list)
    pred_file = defaultdict(list)
    for f in glob.glob(str(LH_DIR / "*.json.gz")):
        stem = os.path.basename(f)[:-8]
        d = json.load(gzip.open(f))
        lh_by_cik[int(d["cik"])].append(stem)
        for e in d.get("entities") or []:   # predecessor registrants merged into a long-history file
            if e.get("cik") and int(e["cik"]) != int(d["cik"]):
                pred_file[int(e["cik"])].append(stem)
    cur_cik = {}
    for f in glob.glob(str(HIST_DIR / "*" / "history.json")):
        h = json.load(open(f))
        cur_cik[h["ticker"]] = int(h["cik"])
    rem = json.load(open(SOURCES / "removed_since_2000.json"))
    removal = defaultdict(list)  # ticker -> [(date, cik)]
    for c in rem["companies"]:
        for e in c["events"]:
            removal[e["ticker"]].append((e["date"], int(c["cik"])))
    for e in rem["excluded"]:   # removed tickers whose registrant is a current member again
        if e.get("cik"):
            removal[e["ticker"]].append((e["date"], int(e["cik"])))
    for r in csv.DictReader(open(SOURCES / "removal_cik_overrides.csv")):
        removal[r["removal_ticker"]] = [x for x in removal[r["removal_ticker"]] if x[0] != r["removal_date"]] + [(r["removal_date"], int(r["cik"]))]
    alias, dated = {}, {}
    for r in csv.DictReader(open(one("pitindex_ticker_renames_*.csv"))):
        alias[r["old_ticker"]] = r["new_ticker"]
        dated[r["old_ticker"]] = r["date"]
    for r in csv.DictReader(open(SOURCES / "ticker_aliases.csv")):
        alias[r["old_ticker"]] = r["new_ticker"]

    def stem_for(cik, ticker):
        c = lh_by_cik.get(cik, []) or pred_file.get(cik, [])
        if not c:
            return ""
        if ticker in c:
            return ticker
        return sorted(c, key=len)[0]

    def resolve(t, date):
        # 1) a removal event that closes the membership spell containing this date
        for d, cik in sorted(removal.get(t, [])):
            if d > date and all(t in members_at(x) for x, _ in snaps if date <= x < d):
                return cik, f"removal event {d}"
        # 2) follow renames/aliases to a current member
        seen, x = set(), t
        # A dated rename applies to any date before it, even when a current member now uses the old ticker
        # (IR was Ingersoll-Rand plc, now TT, until 2020; today IR is a different company).
        while x in dated and date < dated[x] and x not in seen:
            seen.add(x)
            x = alias[x]
        while x not in cur_cik and x in alias and x not in seen:
            seen.add(x)
            x = alias[x]
        if x in cur_cik:
            return cur_cik[x], ("current member" if x == t else f"alias {t}->{x}")
        return None, "unresolved"

    out = []
    for cq, qd in quarter_ends((2009, 1), (2026, 4)):
        date = min(qd, "2026-12-07")
        for t in sorted(members_at(date)):
            cik, how = resolve(t, date)
            out.append({"quarter": cq, "quarter_end": qd, "index_ticker": t, "cik": cik or "",
                        "company": stem_for(cik, t) if cik else "", "basis": how})
    DERIVED.mkdir(parents=True, exist_ok=True)
    with open(DERIVED / "membership.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    # summary
    by_q = defaultdict(lambda: [0, 0, 0])
    for r in out:
        b = by_q[r["quarter"]]; b[0] += 1; b[1] += bool(r["cik"]); b[2] += bool(r["company"])
    for q in sorted(by_q)[::8] + [sorted(by_q)[-1]]:
        print(q, "members", by_q[q][0], "with CIK", by_q[q][1], "with data file", by_q[q][2])
    unres = sorted(set(r["index_ticker"] for r in out if not r["cik"] and r["quarter"] >= "2009Q4"))
    nofile = sorted(set((r["index_ticker"], r["cik"]) for r in out if r["cik"] and not r["company"] and r["quarter"] >= "2009Q4"))
    print("unresolved tickers", len(unres), unres)
    print("CIK but no data file", len(nofile), nofile)


if __name__ == "__main__":
    main()
