"""Daily S&P 500 price to next-four-quarters FCF, with the forward window rolling per company.

Denominator, for each trading day d and each member:
  Q = the company's latest fiscal quarter whose 10-Q or 10-K was filed on or before d (SEC filing date from EDGAR's
      filing index, cache/submissions, matched on the filing's report date within 5 days of the quarter's period end).
  The forward window is the four fiscal quarters after Q (Q+1 to Q+4), taken from data/derived/fcf_quarterly.csv:
  realized FCF where the quarter has been reported (as of today), model projections otherwise, labeled as before.
  The index denominator on d is the sum of those windows over members covered that day, so it steps company by
  company through each earnings season.
Numerator (index-level carry-forward): t is the most recent calendar quarter-end on or before d. Each covered
member's market cap at t (data/derived/caps.csv) is scaled by the S&P 500 index level, ^GSPC close on d divided by the
^GSPC close on the last trading day on or before t. Membership is the quarter-end membership at t.
A member is covered on d when it has a market cap at t, a filed quarter on or before d, and FCF for all four
quarters of its window.
Index levels: Yahoo Finance ^GSPC daily close through yfinance, saved to data/derived/gspc_daily.csv.
Output: outputs/sp500_pfcf_daily.csv
"""
import csv, json, bisect, datetime as dt
from collections import defaultdict
from config import DERIVED, OUTPUTS, CACHE, q_add

D = dt.date.fromisoformat


def gspc():
    p = CACHE / "yahoo" / "GSPC_daily.json"
    d = {}
    try:
        import yfinance as yf
        h = yf.Ticker("^GSPC").history(start="2009-12-01", end=(dt.date.today() + dt.timedelta(days=1)).isoformat(), auto_adjust=False)
        d = {str(k.date()): float(v) for k, v in h["Close"].items()} if len(h) else {}
    except Exception:
        pass
    if d:
        json.dump(d, open(p, "w"))
    else:
        d = json.load(open(p))
    with open(DERIVED / "gspc_daily.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["date", "gspc_close"]); w.writerows(sorted(d.items()))
    return d


def filing_dates(ciks):
    out = []
    for c in ciks:
        p = CACHE / "submissions" / f"{c}.json"
        if p.exists():
            out += [f for f in json.load(open(p))["filings"] if f[1] in ("10-Q", "10-K", "10-KT", "10-QT", "20-F", "40-F") and f[3]]
    return out


def main():
    g = gspc()
    last = json.load(open(OUTPUTS / "summary.json"))["as_of_close"]   # stop at the latest close used for market caps
    days = sorted(d for d in g if d <= last)
    comps = {r["company"]: r for r in csv.DictReader(open(DERIVED / "companies.csv"))}
    caps = {(r["date"], r["company"]): float(r["market_cap"]) for r in csv.DictReader(open(DERIVED / "caps.csv")) if r["market_cap"] and r["date"] != "latest"}
    fcf = defaultdict(dict)
    for r in csv.DictReader(open(DERIVED / "fcf_quarterly.csv")):
        fcf[r["company"]][r["cal_quarter"]] = (float(r["fcf"]) if r["fcf"] not in ("", "None") else None, r["status"], r["period_end"])
    basket = defaultdict(set)
    for r in csv.DictReader(open(DERIVED / "membership.csv")):
        if r["company"]:
            basket[r["quarter_end"]].add(r["company"])
    # per company: sorted (filed, Q cal quarter) events; each event fixes the window Q+1..Q+4
    events, nofiled = {}, []
    needed = set().union(*basket.values())
    for comp in needed:
        ciks = [c for c in (comps.get(comp, {}).get("ciks") or comps.get(comp, {}).get("cik") or "").split(";") if c]
        fl = filing_dates(ciks)
        ends = sorted((r[3], r[2]) for r in fl)        # (report date, filed)
        ev = []
        for cq, (v, st, pe) in fcf.get(comp, {}).items():
            if st != "A" or not pe:
                continue
            # first filing whose report date is within 5 days of the period end
            lo = (D(pe) - dt.timedelta(days=5)).isoformat(); hi = (D(pe) + dt.timedelta(days=5)).isoformat()
            i = bisect.bisect_left(ends, (lo, ""))
            fd = [f for rd, f in ends[i:] if rd <= hi]
            if fd:
                ev.append((min(fd), cq))
        if not ev:
            nofiled.append(comp); continue
        ev.sort()
        win = []
        for filed, cq in ev:
            vals = [fcf[comp].get(q_add(cq, k)) for k in range(1, 5)]
            if all(x and x[0] is not None for x in vals):
                win.append((filed, cq, sum(x[0] for x in vals), sum(x[0] for x in vals if x[1] == "E")))
            else:
                win.append((filed, cq, None, None))
        events[comp] = win
    qends = sorted(basket)
    out = []
    for d in days:
        i = bisect.bisect_right(qends, d) - 1
        if i < 0 or d < "2010-03-31":
            continue
        t = qends[i]
        ref = max(x for x in days if x <= t) if days[0] <= t else None
        if not ref:
            continue
        sc = g[d] / g[ref]
        row = {"date": d, "gspc_close": g[d], "cap_quarter_end": t, "gspc_ref_close": g[ref]}
        for name, keep in (("all", lambda c: True), ("exfin", lambda c: comps.get(c, {}).get("financial") != "1")):
            cap = f = proj = 0.0; n = nm = 0
            for comp in basket[t]:
                if not keep(comp):
                    continue
                nm += 1
                k = caps.get((t, comp))
                ev = events.get(comp)
                if k is None or not ev:
                    continue
                j = bisect.bisect_right(ev, (d, "~")) - 1
                if j < 0 or ev[j][2] is None:
                    continue
                cap += k * sc; f += ev[j][2]; proj += ev[j][3]; n += 1
            row[f"{name}_members"] = nm
            row[f"{name}_members_covered"] = n
            row[f"{name}_cap_covered_tn"] = round(cap / 1e12, 6)
            row[f"{name}_fcf_next4q_covered_bn"] = round(f / 1e9, 3)
            row[f"{name}_p_fcf_next4q"] = round(cap / f, 4) if f > 0 else ""
            row[f"{name}_projected_share_of_fcf"] = round(proj / f, 6) if f else ""
        row["segment"] = "realized" if not row["all_projected_share_of_fcf"] else "partly projected"
        out.append(row)
    with open(OUTPUTS / "sp500_pfcf_daily.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    s = json.load(open(OUTPUTS / "summary.json"))
    for k in ("all", "exfin"):
        v = [(r["date"], r[f"{k}_p_fcf_next4q"], r[f"{k}_projected_share_of_fcf"]) for r in out if r[f"{k}_p_fcf_next4q"] != ""]
        vs = sorted(x[1] for x in v)
        s[k]["daily"] = {"first": v[0][0], "last": v[-1], "min": min(v, key=lambda x: x[1])[:2], "max": max(v, key=lambda x: x[1])[:2],
                         "median": vs[len(vs) // 2], "n_days": len(v),
                         "first_partly_projected_day": next((r["date"] for r in out if r[f"{k}_projected_share_of_fcf"] not in ("", 0, 0.0)), None)}
    s["daily_method"] = "per-company forward window keyed to SEC filing dates; numerator: quarter-end caps scaled by ^GSPC (src/s06b_daily.py)"
    s["daily_companies_without_filing_dates"] = sorted(nofiled)
    json.dump(s, open(OUTPUTS / "summary.json", "w"), indent=1)
    print("daily rows", len(out), "companies without filing dates", len(nofiled), nofiled[:20])
    print({k: s[k]["daily"] for k in ("all", "exfin")})


if __name__ == "__main__":
    main()
