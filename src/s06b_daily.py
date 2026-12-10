"""Daily S&P 500 price to next-four-quarters FCF from members' own daily closes.

Numerator, for each trading day d: the sum over covered members of the member's own close on d times the share
count the src/s05_caps.py rule selects on d (the most recent count filed on or before d; multi-class companies sum
their classes, listed second classes at their own close). The rule is re-run for a member whenever a filing, a
split, or the 200-day staleness limit could change its count. Daily closes come from the same source and symbol as
the member's quarter-end close in data/derived/caps.csv for the quarter that contains d: Massive day files from
2021-12-31, and before that Yahoo (split-unadjusted), FINSABER or Tiingo.
Fallback: a member-day with no own close (or no count) uses the member's quarter-end market cap scaled by the S&P
500 index level (^GSPC close on d over the ^GSPC close at the quarter-end). The daily CSV reports the share of covered
market cap that comes from the fallback.
Membership on d is the membership at the most recent calendar quarter-end t on or before d (the same basket as the
quarterly series).
Denominator, for each day d and member: Q = the company's latest fiscal quarter whose 10-Q or 10-K was filed on or
before d (SEC filing date from EDGAR's filing index, matched on report date within 5 days of the period end); the
window is the four fiscal quarters after Q. Realized FCF where reported as of today, model projections otherwise.
A member is covered on d when it has a market cap on d (own or fallback) and FCF for all four window quarters.
Outputs: outputs/sp500_pfcf_daily.csv, data/derived/gspc_daily.csv; daily statistics added to outputs/summary.json
"""
import csv, json, bisect, gzip, io, datetime as dt
from collections import defaultdict
from config import DERIVED, OUTPUTS, CACHE, SOURCES, q_add
import s05_caps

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


class Prices:
    """Daily unadjusted closes by source and symbol."""
    def __init__(self, need):
        self.need = need   # source -> set of symbols
        self.m = self._massive()
        self.f = self._finsaber()
        self.y, self.t = {}, {}
        res = CACHE / "tiingo" / "resolved.json"
        self.tres = json.load(open(res)) if res.exists() else {}

    def _massive(self):
        syms = self.need.get("massive", set())
        cp = CACHE / "massive_daily_needed.json"
        files = sorted((CACHE / "massive").glob("*.csv.gz"))
        if cp.exists():
            j = json.load(open(cp))
            if set(j["syms"]) >= syms and j["n_files"] == len(files):
                return j["px"]
        px = defaultdict(dict)
        for f in files:
            day = f.name[:10]
            for line in gzip.decompress(f.read_bytes()).decode().splitlines()[1:]:
                t = line.split(",", 1)[0]
                if t in syms:
                    r = line.split(",")
                    px[t][day] = float(r[3])   # ticker,volume,open,close,...
        json.dump({"syms": sorted(syms), "n_files": len(files), "px": px}, open(cp, "w"))
        return px

    def _finsaber(self):
        syms = self.need.get("finsaber", set())
        cp = CACHE / "finsaber" / "daily_needed.json"
        if cp.exists():
            j = json.load(open(cp))
            if set(j["syms"]) >= syms:
                return j["px"]
        px = defaultdict(dict)
        with open(CACHE / "finsaber" / "all_sp500_prices_2000_2024_delisted_include.csv") as fh:
            for r in csv.DictReader(fh):
                if r["symbol"] in syms and r["date"][:10] >= "2009-09-01" and r["close"]:
                    px[r["symbol"]][r["date"][:10]] = float(r["close"])
        json.dump({"syms": sorted(syms), "px": px}, open(cp, "w"))
        return px

    def yahoo(self, sym):
        if sym not in self.y:
            p = CACHE / "yahoo" / f"{sym}.json"
            h = json.load(open(p)) if p.exists() else {"close": {}, "splits": {}}
            spl = sorted((d, r) for d, r in h["splits"].items() if r > 0)
            out = {}
            for d, c in h["close"].items():
                f = 1.0
                for sd, r in spl:
                    if sd > d:
                        f *= r
                out[d] = c * f
            self.y[sym] = out
        return self.y[sym]

    def tiingo(self, comp, sym):
        k = f"{comp}|{sym}"
        if k not in self.t:
            perma = (self.tres.get(k) or self.tres.get(f"{comp}|{sym.replace('.', '-')}") or {}).get("permaTicker")
            p = CACHE / "tiingo" / "prices" / f"{perma}.json"
            self.t[k] = {r["date"][:10]: float(r["close"]) for r in (json.load(open(p)) or [])} if perma and p.exists() else {}
        return self.t[k]

    def series(self, source, comp, sym):
        if source.startswith("massive"):
            return self.m.get(sym, {})
        if source.startswith("yahoo"):
            return self.yahoo(sym)
        if source == "finsaber":
            return self.f.get(sym, {})
        if source == "tiingo":
            return self.tiingo(comp, sym)
        return {}

    def own(self, sym, d):
        if d >= "2021-12-31":
            return self.m.get(sym, {}).get(d)
        return self.yahoo(sym.replace(".", "-")).get(d)


def main():
    g = gspc()
    summ = json.load(open(OUTPUTS / "summary.json"))
    last = summ["as_of_close"]
    days = sorted(d for d in g if "2010-03-31" <= d <= last)
    comps = {r["company"]: r for r in csv.DictReader(open(DERIVED / "companies.csv"))}
    caprow = {}
    for r in csv.DictReader(open(DERIVED / "caps.csv")):
        if r["date"] != "latest":
            caprow[(r["date"], r["company"])] = r
    fcf = defaultdict(dict)
    for r in csv.DictReader(open(DERIVED / "fcf_quarterly.csv")):
        fcf[r["company"]][r["cal_quarter"]] = (float(r["fcf"]) if r["fcf"] not in ("", "None") else None, r["status"], r["period_end"])
    basket = defaultdict(set)
    for r in csv.DictReader(open(DERIVED / "membership.csv")):
        if r["company"]:
            basket[r["quarter_end"]].add(r["company"])
    qends = sorted(basket)
    conv_own = {r["own_symbol"] for r in csv.DictReader(open(SOURCES / "share_class_conversions.csv")) if r["own_symbol"]}
    need = defaultdict(set)
    for (t, comp), r in caprow.items():
        src = r["price_source"]
        need["massive" if src.startswith("massive") else src].add(r["symbol"])
    need["massive"] |= conv_own
    P = Prices(need)
    select = s05_caps.make_selector()

    # forward-window events per company (filing date of each fiscal quarter)
    def window_events(comp):
        ciks = [c for c in (comps.get(comp, {}).get("ciks") or comps.get(comp, {}).get("cik") or "").split(";") if c]
        ends = sorted((r[3], r[2]) for r in filing_dates(ciks))
        ev = []
        for cq, (v, st, pe) in fcf.get(comp, {}).items():
            if st != "A" or not pe:
                continue
            lo = (D(pe) - dt.timedelta(days=5)).isoformat(); hi = (D(pe) + dt.timedelta(days=5)).isoformat()
            i = bisect.bisect_left(ends, (lo, ""))
            fd = [f for rd, f in ends[i:] if rd <= hi]
            if fd:
                ev.append((min(fd), cq))
        out = []
        for filed, cq in sorted(ev):
            vals = [fcf[comp].get(q_add(cq, k)) for k in range(1, 5)]
            ok = all(x and x[0] is not None for x in vals)
            out.append((filed, cq, sum(x[0] for x in vals) if ok else None, sum(x[0] for x in vals if x[1] == "E") if ok else None))
        return out

    # per-day accumulators
    keys = ("all", "exfin")
    acc = {d: {k: [0.0, 0.0, 0.0, 0.0, 0, 0] for k in keys} for d in days}   # cap, fcf, proj, fallback cap, n covered, n members
    tq = {d: qends[bisect.bisect_right(qends, d) - 1] for d in days}
    ref = {t: max((x for x in g if x <= t), default=None) for t in qends}
    members = set().union(*(basket[t] for t in set(tq.values())))
    stats = defaultdict(int)
    for n_c, comp in enumerate(sorted(members)):
        fin = comps.get(comp, {}).get("financial") == "1"
        wev = window_events(comp)
        e = select.facts(comp) if comps.get(comp, {}).get("cik") else {"so": [], "wb": [], "lh": [], "cov": []}
        filed = set()
        for x in e["so"]:
            filed.add(x[2] or "")
        for x in e["wb"]:
            filed.add(x[2] or "")
        for x in e["lh"]:
            filed.add(x[2])
        for x in e["cov"]:
            filed.add(x[0])
        filed.discard("")
        evd = set(filed) | {(D(f) + dt.timedelta(days=201)).isoformat() for f in filed}
        for s in (comp.replace(".", "-"),):
            evd |= {d for d, r in select.splits.get(s, [])}
        cdays = [d for d in days if comp in basket[tq[d]]]
        cur_key, cur_sel, cur_t = None, None, None
        evs = sorted(evd)
        for d in cdays:
            t = tq[d]
            row = caprow.get((t, comp))
            j = bisect.bisect_right(wev, (d, "~")) - 1
            win = wev[j] if j >= 0 and wev[j][2] is not None else None
            cap, fb = None, False
            if row is not None and (row["market_cap"] or row["close"]):
                ser = P.series(row["price_source"], comp, row["symbol"])
                px = ser.get(d)
                if px is not None and row["market_cap"]:
                    k = (t, bisect.bisect_right(evs, d))
                    if k != cur_key:
                        cur_key = k
                        cur_sel = select(comp, d, row["symbol"], px, False, lambda s: P.own(s, d))
                    s = cur_sel
                    if s:
                        if s["parts"]:
                            cap = sum(pt["shares"] * ((P.own(pt["own_symbol"], d) if pt["own_symbol"] else None) or pt["ratio"] * px) for pt in s["parts"])
                        else:
                            cap = s["shares"] * px
                        if cap < 1e8:
                            cap = None
                if cap is None and row["market_cap"] and ref[t]:
                    cap = float(row["market_cap"]) * g[d] / g[ref[t]]; fb = True
            for k in keys:
                if k == "exfin" and fin:
                    continue
                a = acc[d][k]
                a[5] += 1
                if cap is not None and win:
                    a[0] += cap; a[1] += win[2]; a[2] += win[3]; a[3] += cap if fb else 0.0; a[4] += 1
            stats["member_days"] += 1
            stats["own" if cap is not None and not fb else "fallback" if fb else "no_cap"] += 1
        if n_c % 100 == 0:
            print("companies", n_c, len(members), flush=True)
    out = []
    for d in days:
        row = {"date": d, "gspc_close": g[d], "basket_quarter_end": tq[d]}
        for k in keys:
            cap, f, proj, fb, n, nm = acc[d][k]
            row.update({f"{k}_members": nm, f"{k}_members_covered": n, f"{k}_cap_covered_tn": round(cap / 1e12, 6),
                        f"{k}_fcf_next4q_covered_bn": round(f / 1e9, 3), f"{k}_p_fcf_next4q": round(cap / f, 4) if f > 0 else "",
                        f"{k}_projected_share_of_fcf": round(proj / f, 6) if f else "", f"{k}_fallback_share_of_cap": round(fb / cap, 6) if cap else ""})
        row["segment"] = "realized" if not row["all_projected_share_of_fcf"] else "partly projected"
        out.append(row)
    with open(OUTPUTS / "sp500_pfcf_daily.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    for k in keys:
        v = [(r["date"], r[f"{k}_p_fcf_next4q"], r[f"{k}_projected_share_of_fcf"]) for r in out if r[f"{k}_p_fcf_next4q"] != ""]
        vs = sorted(x[1] for x in v)
        tot = sum(acc[d][k][0] for d in days); fbt = sum(acc[d][k][3] for d in days)
        pre = [d for d in days if d < "2022-01-01"]; post = [d for d in days if d >= "2022-01-01"]
        share = lambda ds: sum(acc[d][k][3] for d in ds) / max(1e-9, sum(acc[d][k][0] for d in ds))
        summ[k]["daily"] = {"first": v[0][0], "last": v[-1], "min": min(v, key=lambda x: x[1])[:2], "max": max(v, key=lambda x: x[1])[:2],
                            "median": vs[len(vs) // 2], "n_days": len(v),
                            "first_partly_projected_day": next((r["date"] for r in out if r[f"{k}_projected_share_of_fcf"] not in ("", 0, 0.0)), None),
                            "fallback_share_of_cap_all_days": fbt / tot if tot else None,
                            "fallback_share_of_cap_before_2022": share(pre), "fallback_share_of_cap_from_2022": share(post),
                            "fallback_share_of_cap_max_day": max(((r["date"], r[f"{k}_fallback_share_of_cap"]) for r in out if r[f"{k}_fallback_share_of_cap"] != ""), key=lambda x: x[1])}
    summ["daily_method"] = "members' own daily closes x the share count selected on each day; index-scaled quarter-end cap as fallback (src/s06b_daily.py)"
    summ["daily_member_days"] = dict(stats)
    json.dump(summ, open(OUTPUTS / "summary.json", "w"), indent=1)
    print("daily rows", len(out), dict(stats))
    print({k: summ[k]["daily"] for k in keys})


if __name__ == "__main__":
    main()
