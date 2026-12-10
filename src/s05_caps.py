"""Market capitalization per member and quarter-end: unadjusted close times as-reported shares.

Share count, in order of preference:
  1. dei:EntityCommonStockSharesOutstanding from the cover page nearest the quarter-end (within 100 days,
     later cover dates first; if none, the last one within 200 days before), restated to the quarter-end
     with the splits that fall between the count's filing date and the quarter-end.
     For the latest close, the most recent count within 365 days.
  2. us-gaap:WeightedAverageNumberOfSharesOutstandingBasic for the 3-month period ending nearest the
     quarter-end (within 100 days, because 10-K filers report no separate fourth-quarter count), as first filed.
  3. Weighted basic shares from the long-history files (which add up share classes and back out
     net income / EPS where a filer reports no share row). Those files restate older counts for later
     splits and record each restatement as "adjusted xN for split"; the script divides those back out.
If the cover-page count is below 80% of the weighted count for the same quarter, the filer tagged only
one share class on the cover, and the weighted count is used instead.
Facts are merged across a company's current and predecessor SEC registrants.
A member with no price or no share count gets no market cap and counts as uncovered.
Output: data/derived/caps.csv
"""
import csv, gzip, json, re, datetime as dt
from collections import defaultdict
from config import DERIVED, CACHE, SOURCES, LH_DIR

D = dt.date.fromisoformat


def lh_shares(stem):
    p = LH_DIR / f"{stem}.json.gz"
    if not p.exists():
        return []
    d = json.load(gzip.open(p))
    vals = (d["lines"].get("shares_basic") or {})
    srcs = (d["src"].get("shares_basic") or {})
    out = []
    for lab, v in vals.items():
        end = d["ends"].get(lab)
        if not v or not end:
            continue
        s = srcs.get(lab) or ""
        m = re.search(r"\d{10}-(\d{2})-\d{6}", s)
        if m and 2000 + int(m.group(1)) < (D(end) + dt.timedelta(days=1)).year:
            continue  # label points at the wrong fiscal year
        f = 1.0
        for n in re.findall(r"adjusted x([\d.]+) for split", s):
            f *= float(n)
        out.append((end, v / f))
    return out


def choose(cands):
    """Pick one share count from up to three as-reported candidates (cover page, weighted basic as first
    filed, long-history weighted basic).
    Three candidates: the median, so one bad count (one class only on the cover, a count stated after a
    merger, or a value tagged in thousands) is outvoted.
    Two candidates within 20%: the first in the order above.
    Two that disagree: a cover count below 80% of the weighted count means one class on the cover, so the
    weighted count is used, unless the weighted count is over 50x larger (a tagging scale error); a cover
    count 1.25x to 3x the weighted count means the cover date falls after a merger or issuance, so the
    weighted count is used; beyond 3x the weighted count is taken as a tagging scale error."""
    if not cands:
        return None
    if len(cands) == 1:
        return cands[0]
    if len(cands) >= 3:
        return sorted(cands[:3], key=lambda c: c[0])[1]
    a, b = cands
    r = a[0] / b[0] if b[0] else float("inf")
    if 0.8 <= r <= 1.25:
        return a
    if a[2] != "dei_cover_shares":
        return a if 0.5 < r < 2 else None
    if r < 0.8:
        return b if r > 1 / 50 else a
    return b if r <= 3 else a


def post_checks(out, comps, facts):
    """1) Drop a quarter whose share count is more than 1.5x away from both neighbouring quarters while
    those neighbours agree within 20% (an isolated restatement or basis error).
    2) Compare each market cap with the filer's own dei:EntityPublicFloat for the nearest quarter-end.
    Public float excludes affiliates' shares, so cap/float sits near 1 to 2. For a removed company priced
    from Yahoo, a ratio outside 0.33 to 5 that is not a factor-of-1000 tagging error (cap/float within 0.33 to 3 after scaling by 1000, 10^6 or 10^9) in the float fact
    means Yahoo's symbol now points at a different security, and all of that company's Yahoo prices are dropped."""
    import math
    by = defaultdict(list)
    for r in out:
        if r["shares"] and r["date"] != "latest":
            by[r["company"]].append(r)
    dropped_shares = 0
    for comp, rs in by.items():
        rs.sort(key=lambda r: r["date"])
        for i in range(1, len(rs) - 1):
            a, b, c = float(rs[i - 1]["shares"]), float(rs[i]["shares"]), float(rs[i + 1]["shares"])
            if 0.8 < a / c < 1.25 and (b / a > 1.5 or b / a < 1 / 1.5) and (b / c > 1.5 or b / c < 1 / 1.5):
                rs[i]["note"] = f"share count {b:.0f} dropped: neighbours {a:.0f} and {c:.0f}"
                rs[i]["market_cap"] = ""
                dropped_shares += 1
    val, bad_yahoo = [], set()
    capby = defaultdict(list)
    for r in out:
        if r["market_cap"] and r["date"] != "latest":
            capby[r["company"]].append(r)
    for comp, rs in capby.items():
        for d, v, filed, form in facts(comp)["pf"]:
            if not v:
                continue
            best = min(rs, key=lambda r: abs((D(r["date"]) - D(d)).days))
            if abs((D(best["date"]) - D(d)).days) > 45:
                continue
            x = float(best["market_cap"]) / v
            scale_err = any(0.33 <= x / 1000 ** k <= 3 for k in (-4, -3, -2, -1, 1, 2, 3, 4))
            flag = (x < 0.33 or x > 5) and not scale_err
            val.append({"company": comp, "quarter_end": best["date"], "float_date": d, "market_cap": best["market_cap"],
                        "public_float": v, "ratio": x, "float_tag_scale_error": int(scale_err), "flag": int(flag),
                        "price_source": best["price_source"], "shares_source": best["shares_source"]})
            if flag and best["price_source"].startswith("yahoo") and comps.get(comp, {}).get("current_model") != "1":
                bad_yahoo.add(comp)
    for r in out:
        if r["company"] in bad_yahoo and r["price_source"].startswith("yahoo") and r["market_cap"]:
            r["market_cap"] = ""
            r["note"] = (r.get("note", "") + " yahoo price dropped: failed the public float check").strip()
    with open(DERIVED / "validation_public_float.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(val[0])); w.writeheader(); w.writerows(val)
    rat = sorted(v["ratio"] for v in val if not v["float_tag_scale_error"])
    print("public float checks", len(val), "median cap/float", round(rat[len(rat) // 2], 3), "flagged", sum(v["flag"] for v in val),
          "isolated share drops", dropped_shares, "yahoo-dropped companies", sorted(bad_yahoo))
    return out


def main():
    comps = {r["company"]: r for r in csv.DictReader(open(DERIVED / "companies.csv"))}
    prices = list(csv.DictReader(open(DERIVED / "prices.csv")))
    alt_px = {(p["date"], p["company"][:-4]): p for p in prices if p["company"].endswith("|alt")}
    prices = [p for p in prices if not p["company"].endswith("|alt")]
    splits = defaultdict(list)
    for r in csv.DictReader(open(DERIVED / "splits.csv")):
        splits[r["symbol"]].append((r["date"], float(r["ratio"])))
    ov = {r["company"]: r for r in csv.DictReader(open(SOURCES / "price_class_overrides.csv"))}
    cache = {}

    def facts(comp):
        if comp not in cache:
            c = comps.get(comp, {})
            m = {"so": [], "wb": [], "pf": []}
            for cik in (c.get("ciks") or c.get("cik") or "").split(";"):
                if not cik:
                    continue
                try:
                    e = json.load(open(CACHE / "companyfacts" / f"{int(cik)}.json"))
                except FileNotFoundError:
                    continue
                for k in m:
                    m[k] += e[k]
            if ov.get(comp, {}).get("skip_dei_cover_shares") == "1":
                m["so"] = []
            m["lh"] = lh_shares(comp)
            cache[comp] = m
        return cache[comp]

    def split_factor(syms, a, b):
        f = 1.0
        for s in syms:
            if splits.get(s):
                for d, r in splits[s]:
                    if a < d <= b and r > 0:
                        f *= r
                break
        return f

    def restate(v, d, qd, syms):
        return v / split_factor(syms, qd, d) if d > qd else v * split_factor(syms, d, qd)

    out = []
    for p in prices:
        comp = p["company"]
        c = comps.get(comp, {})
        latest = p["date"] == "latest"
        qd = p["trade_date"] if latest else p["date"]
        row = {"date": p["date"], "trade_date": p["trade_date"], "company": comp, "symbol": p["symbol"],
               "close": p["close_unadjusted"], "price_source": p["source"], "shares": "", "shares_source": "",
               "shares_date": "", "market_cap": "", "note": ""}
        if not c.get("cik") or not qd:
            out.append(row); continue
        e = facts(comp)
        syms = [comp.replace(".", "-"), p["symbol"].replace(".", "-")]
        q = D(qd)
        # 1) cover page
        byd = defaultdict(dict)
        for d, v, filed, form, accn in e["so"]:
            byd[d].setdefault((filed or "", accn), set()).add(v)
        dei = None
        if latest:
            rec = sorted(d for d in byd if 0 <= (q - D(d)).days <= 365)
            if rec:
                d = rec[-1]
        else:
            cands = sorted((0 if (D(d) - q).days >= -5 else 1, abs((D(d) - q).days), d) for d in byd if abs((D(d) - q).days) <= 100)
            if not cands:  # some filers stop tagging the cover count; fall back to the last one within 200 days
                cands = sorted((1, abs((D(d) - q).days), d) for d in byd if 0 < (q - D(d)).days <= 200)
            d = cands[0][2] if cands else None
            rec = [d] if d else []
        if rec:
            first = sorted(byd[d])[0]
            v = sum(byd[d][first])
            if v > 0:
                # A count is stated on the share basis in force when the filing was made.
                dei = (restate(v, max(d, first[0] or d), qd, syms), d)
        # 2) weighted basic, first filed; 3) long history
        win = (lambda d: 0 <= (q - D(d)).days <= 365) if latest else (lambda d: abs((D(d) - q).days) <= 100 or 0 < (q - D(d)).days <= 200)
        wb = sorted((abs((D(d) - q).days), d, v, filed) for d, v, filed, *_ in e["wb"] if v and win(d))
        lh = sorted((abs((D(d) - q).days), d, v) for d, v in e["lh"] if win(d))
        cands = []
        if dei:
            cands.append((dei[0], dei[1], "dei_cover_shares"))
        if wb:
            cands.append((restate(wb[0][2], max(wb[0][1], wb[0][3] or wb[0][1]), qd, syms), wb[0][1], "weighted_basic_first_filed"))
        if lh:
            basis = (D(lh[0][1]) + dt.timedelta(days=40)).isoformat()
            cands.append((restate(lh[0][2], basis, qd, syms), lh[0][1], "long_history_weighted_basic"))
        # An S&P 500 member worth under $100 million at the quarter's close is a count tagged in
        # thousands or millions, not a real share count.
        # No US issuer has had 50 billion shares outstanding, so a larger count is a tagging scale error.
        pxv = float(p["close_unadjusted"]) if p["close_unadjusted"] else None
        cands = [c for c in cands if c[0] <= 5e10]
        if pxv:
            cands = [c for c in cands if c[0] * pxv >= 1e8]
        # The long-history count usually copies the same XBRL fact as the weighted count; when the two agree
        # within 2% they are one source, not two votes.
        w = [c for c in cands if c[2] == "weighted_basic_first_filed"]
        if w:
            cands = [c for c in cands if not (c[2] == "long_history_weighted_basic" and abs(c[0] / w[0][0] - 1) < 0.02)]
        pick = choose(cands)
        shares = None
        if pick:
            shares = pick[0]; row.update(shares_source=pick[2], shares_date=pick[1])
        px = p["close_unadjusted"]
        if comp in ov:
            a = alt_px.get((p["date"], comp))
            px = a["close_unadjusted"] if a else ""
            row.update(symbol=ov[comp]["alt_symbol"], close=px)
        if shares:
            row["shares"] = shares
            if px:
                row["market_cap"] = float(px) * shares
        out.append(row)
    out = post_checks(out, comps, facts)
    with open(DERIVED / "caps.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    print("rows", len(out), "with cap", sum(1 for r in out if r["market_cap"]), "no price", sum(1 for r in out if not r["close"]),
          "no shares", sum(1 for r in out if r["close"] and not r["shares"]))


if __name__ == "__main__":
    main()
