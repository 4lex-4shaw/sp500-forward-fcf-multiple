"""Market capitalization per member and quarter-end: the calendar quarter-end close times the most recent share
count published on or before that date. "Published" means the SEC filing date of the 10-Q/10-K that states the count,
so no count filed after the quarter-end is ever used (no lookahead). The same rule applies to every member and quarter.

Share count candidates, each the most recent one filed on or before the quarter-end and filed within 200 days of it
(365 days for the latest close):
  1. dei:EntityCommonStockSharesOutstanding, the cover-page count (as of the cover date).
  2. us-gaap:WeightedAverageNumberOfSharesOutstandingBasic for a 3-month period, as first filed.
  3. Weighted basic shares from the long-history files, with the filing date looked up from the cited accession
     number in EDGAR's filing index; later "adjusted xN for split" restatements are divided back out.
Each candidate is restated to the quarter-end for splits between the count's filing date (a count is stated on the
share basis in force when the filing was made) and the quarter-end. One count is chosen by choose() below.

Companies with more than one class of common stock: when the most recent filing on or before the quarter-end lists
more than one class on its cover (data/derived/cover_class_shares.csv, from s03c/s03e), the market cap is the sum over
classes. A class with its own listed symbol in data/sources/share_class_conversions.csv is priced at its own close; any
other class is priced at its as-converted equivalent: the conversion ratio in that file times the close of the index
symbol. Visa's class B and C ratios are the rates Visa states in the same or an earlier filing
(data/derived/visa_conversion_rates.csv, s03d). A class with no row in the conversions file is left out and logged.

A member with no price or no share count gets no market cap and counts as uncovered.
Output: data/derived/caps.csv, data/derived/caps_multiclass_detail.csv
"""
import csv, gzip, json, re, datetime as dt
from collections import defaultdict
from config import DERIVED, CACHE, SOURCES, LH_DIR

D = dt.date.fromisoformat


ACC = re.compile(r"\d{10}-\d{2}-\d{6}")


def accession_dates():
    out = {}
    for p in (CACHE / "submissions").glob("*.json"):
        for f in json.load(open(p))["filings"]:
            out[f[0]] = f[2]
    return out


def lh_shares(stem, acc_filed):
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
        a = ACC.search(s)
        filed = acc_filed.get(a.group(0)) if a else None
        if filed:
            out.append((end, v / f, filed))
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


def load_conversions():
    conv = defaultdict(list)
    for r in csv.DictReader(open(SOURCES / "share_class_conversions.csv")):
        conv[r["company"]].append(r)
    visa = defaultdict(list)   # class -> [(filed, as_of, rate)]
    vp = DERIVED / "visa_conversion_rates.csv"
    if vp.exists():
        for r in csv.DictReader(open(vp)):
            visa[r["class"]].append((r["filed"], r["as_of"], float(r["rate"])))
    return conv, visa


def class_rule(conv, comp, key, qd):
    rows = [r for r in conv.get(comp, []) if (r["valid_from"] or "0") <= qd <= (r["valid_to"] or "9")]
    for r in rows:
        if r["class_key"] == key:
            return r
    for r in rows:
        if r["class_key"] == "*":
            return r
    return None


def visa_rate(visa, key, qd):
    xs = [x for x in visa.get(key, []) if x[0] <= qd]
    return max(xs)[2] if xs else None


def make_selector():
    """Returns select(comp, qd, sym, pxv, latest, own_close) -> dict or None, the share-count rule above applied at
    date qd (counts filed on or before qd). own_close(symbol) gives a listed second class's close on qd."""
    comps = {r["company"]: r for r in csv.DictReader(open(DERIVED / "companies.csv"))}
    splits = defaultdict(list)
    for r in csv.DictReader(open(DERIVED / "splits.csv")):
        splits[r["symbol"]].append((r["date"], float(r["ratio"])))
    ov = {r["company"]: r for r in csv.DictReader(open(SOURCES / "price_class_overrides.csv"))}
    conv, visa = load_conversions()
    acc_filed = accession_dates()
    cover = defaultdict(lambda: defaultdict(list))   # cik -> accession -> rows
    for r in csv.DictReader(open(DERIVED / "cover_class_shares.csv")):
        if r["filed"]:
            cover[int(r["cik"])][r["accession"]].append(r)
    cache = {}
    excluded_classes = defaultdict(set)

    def facts(comp):
        if comp not in cache:
            c = comps.get(comp, {})
            m = {"so": [], "wb": [], "pf": [], "cov": []}
            for cik in (c.get("ciks") or c.get("cik") or "").split(";"):
                if not cik:
                    continue
                try:
                    e = json.load(open(CACHE / "companyfacts" / f"{int(cik)}.json"))
                except FileNotFoundError:
                    e = {"so": [], "wb": [], "pf": []}
                for k in ("so", "wb", "pf"):
                    m[k] += e[k]
                for accn, rs in cover.get(int(cik), {}).items():
                    m["cov"].append((rs[0]["filed"], accn, rs))
            if ov.get(comp, {}).get("skip_dei_cover_shares") == "1":
                m["so"] = []
            m["lh"] = lh_shares(comp, acc_filed)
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

    def restate(v, basis, qd, syms):
        return v * split_factor(syms, basis, qd) if basis <= qd else v / split_factor(syms, qd, basis)

    def select(comp, qd, sym, pxv, latest=False, own_close=lambda s: None):
        c = comps.get(comp, {})
        if not c.get("cik") or not qd:
            return None
        e = facts(comp)
        syms = [comp.replace(".", "-"), sym.replace(".", "-")]
        q = D(qd)
        maxage = 365 if latest else 200
        ok = lambda filed: filed and filed <= qd and (q - D(filed)).days <= maxage
        # Multi-class: most recent cover with more than one class, filed on or before the date
        covs = sorted(((f, a, rs) for f, a, rs in e["cov"] if ok(f)), key=lambda x: (x[0], x[1]))
        if covs and len(covs[-1][2]) > 1 and comp in conv and pxv:
            f, a, rs = covs[-1]
            cap, econ, parts, notes = 0.0, 0.0, [], []
            for r in rs:
                rule = class_rule(conv, comp, r["class_key"], qd)
                n = restate(float(r["shares"]), f, qd, syms)  # a cover count is stated on the share basis in force on the filing date
                if rule is None:
                    excluded_classes[comp].add(r["class_key"]); notes.append(f"{r['class_key']}:excluded"); continue
                ratio = visa_rate(visa, r["class_key"], qd) if rule["ratio"] == "visa_rate" else float(rule["ratio"])
                if ratio is None:
                    excluded_classes[comp].add(r["class_key"] + " (no rate filed yet)"); notes.append(f"{r['class_key']}:no rate"); continue
                own = own_close(rule["own_symbol"]) if rule["own_symbol"] else None
                if own:
                    v = n * own; how = f"own close {rule['own_symbol']}"
                else:
                    v = n * ratio * pxv; how = f"ratio {ratio:g} x {sym}"
                cap += v; econ += n * ratio
                parts.append({"class_key": r["class_key"], "class_label": r["class_label"], "shares": n, "ratio": ratio,
                              "own_symbol": rule["own_symbol"], "priced_with": how, "class_cap": v, "accession": a})
                notes.append(f"{r['class_key']}:{n:.0f} {how}")
            if cap >= 1e8:
                return {"shares": econ, "source": "cover_classes_as_converted", "shares_date": rs[0]["report_date"] or f, "filed": f,
                        "cap": cap, "parts": parts, "note": "; ".join(notes), "alt": None}
        # 1) cover page (single class)
        byd = defaultdict(dict)
        for d, v, filed, form, accn in e["so"]:
            if ok(filed):
                byd[(filed, d)].setdefault(accn, set()).add(v)
        cands = []
        if byd:
            k = max(byd)
            vals = byd[k][sorted(byd[k])[0]]
            v = sum(vals)
            if v > 0:
                cands.append((restate(v, k[0], qd, syms), k[1], "dei_cover_shares", k[0]))  # basis: filing date
        # 2) weighted basic, first filed; 3) long history
        wb = sorted((filed, d, v) for d, v, filed, *_ in e["wb"] if v and ok(filed))
        if wb:
            cands.append((restate(wb[-1][2], wb[-1][0], qd, syms), wb[-1][1], "weighted_basic_first_filed", wb[-1][0]))
        lh = sorted((filed, d, v) for d, v, filed in e["lh"] if ok(filed))
        if lh:
            cands.append((restate(lh[-1][2], lh[-1][0], qd, syms), lh[-1][1], "long_history_weighted_basic", lh[-1][0]))
        # An S&P 500 member worth under $100 million at the close is a count tagged in thousands or millions, not a
        # real share count. No US issuer has had 50 billion shares outstanding, so a larger count is a tagging scale error.
        cands = [x for x in cands if x[0] <= 5e10]
        if pxv:
            cands = [x for x in cands if x[0] * pxv >= 1e8]
        # The long-history count usually copies the same XBRL fact as the weighted count; when the two agree
        # within 2% they are one source, not two votes.
        w = [x for x in cands if x[2] == "weighted_basic_first_filed"]
        if w:
            cands = [x for x in cands if not (x[2] == "long_history_weighted_basic" and abs(x[0] / w[0][0] - 1) < 0.02)]
        pick = choose(cands)
        if not pick:
            return None
        # data/sources/price_class_overrides.csv: quarters without a multi-class cover are priced with the class the
        # weighted count is stated in
        alt = ov[comp]["alt_symbol"] if comp in ov and ov[comp]["alt_symbol"] else None
        return {"shares": pick[0], "source": pick[2], "shares_date": pick[1], "filed": pick[3], "cap": pxv * pick[0] if pxv and not alt else None,
                "parts": None, "note": "", "alt": alt}

    select.facts = facts
    select.comps = comps
    select.excluded_classes = excluded_classes
    select.splits = splits
    return select


def main():
    select = make_selector()
    comps = select.comps
    prices = list(csv.DictReader(open(DERIVED / "prices.csv")))
    cls_px = {(p["date"], p["company"].split("|cls|")[0], p["symbol"]): p for p in prices if "|cls|" in p["company"] and p["close_unadjusted"]}
    alt_px = {(p["date"], p["company"][:-4]): p for p in prices if p["company"].endswith("|alt")}
    prices = [p for p in prices if "|" not in p["company"]]
    # one price row per company and date: the row priced with the company's own symbol when there are two
    best = {}
    norm = lambda s: s.replace(".", "-").upper()
    for p in prices:
        k = (p["date"], p["company"])
        if k not in best or (norm(p["symbol"]) == norm(p["company"]) and norm(best[k]["symbol"]) != norm(p["company"])) or (not best[k]["close_unadjusted"] and p["close_unadjusted"]):
            best[k] = p
    out, mdetail = [], []
    for p in best.values():
        comp = p["company"]
        latest = p["date"] == "latest"
        qd = p["trade_date"] if latest else p["date"]
        row = {"date": p["date"], "trade_date": p["trade_date"], "company": comp, "symbol": p["symbol"],
               "close": p["close_unadjusted"], "price_source": p["source"], "shares": "", "shares_source": "",
               "shares_date": "", "shares_filed": "", "market_cap": "", "note": ""}
        pxv = float(p["close_unadjusted"]) if p["close_unadjusted"] else None
        own = lambda s: (float(cls_px[(p["date"], comp, s)]["close_unadjusted"]) if (p["date"], comp, s) in cls_px else None)
        s = select(comp, qd, p["symbol"], pxv, latest, own)
        if s:
            row.update(shares=s["shares"], shares_source=s["source"], shares_date=s["shares_date"], shares_filed=s["filed"], note=s["note"])
            if s["alt"]:
                a = alt_px.get((p["date"], comp))
                apx = float(a["close_unadjusted"]) if a and a["close_unadjusted"] else None
                row.update(symbol=s["alt"], close=apx or "")
                if apx:
                    row["market_cap"] = apx * s["shares"]
            elif s["cap"]:
                row["market_cap"] = s["cap"]
            for part in s["parts"] or []:
                mdetail.append({"date": p["date"], "company": comp, "filed": s["filed"], **part})
        out.append(row)
    out = post_checks(out, comps, select.facts)
    with open(DERIVED / "caps.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    if mdetail:
        with open(DERIVED / "caps_multiclass_detail.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(mdetail[0])); w.writeheader(); w.writerows(mdetail)
    late = sum(1 for r in out if r["shares_filed"] and r["shares_filed"] > (r["trade_date"] if r["date"] == "latest" else r["date"]))
    print("rows", len(out), "with cap", sum(1 for r in out if r["market_cap"]), "no price", sum(1 for r in out if not r["close"]),
          "no shares", sum(1 for r in out if r["close"] and not r["shares"]), "counts filed after the quarter-end", late,
          "multi-class rows", sum(1 for r in out if r["shares_source"] == "cover_classes_as_converted"))
    print("classes left out (no conversion row):", {k: sorted(v) for k, v in select.excluded_classes.items()})


if __name__ == "__main__":
    main()
