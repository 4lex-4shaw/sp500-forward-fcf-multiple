"""Quarterly operating cash flow, capex and free cash flow per company.

Realized quarters: the long-history files built from SEC 10-Q/10-K filings (longhist/data/lh/*.json.gz),
filled with the actual (A) columns of the current 3-statement models where the long history has a gap.
Removed companies: the historical 3-statement workbooks built for every S&P 500 removal since 2000
(sp500-analyst/phase3/out_models and phase4/out_models, "Long History" sheet), read with the same priority as the
current models' actual columns.
Projected quarters: the estimate (E) columns of the current models' Cash Flow sheet
("Free cash flow (CFO less capex)" row).
FCF = cash from operations minus capital expenditures (purchases of property, plant and equipment).
A quarter with operating cash flow but no reported capex is left blank, not treated as zero capex.
Output: data/derived/fcf_quarterly.csv, data/derived/companies.csv
"""
import csv, glob, gzip, json, os, re, sys
from collections import defaultdict
from config import DERIVED, SOURCES, LH_DIR, HIST_DIR, MODELS_DIR, ANALYST, cal_quarter

FIN_SIC = lambda s: s is not None and (6000 <= s <= 6499 or (6700 <= s <= 6799 and s != 6798))


def num(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def read_model(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb["Cash Flow"]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    hi = next((i for i, r in enumerate(rows) if r and r[0] == "Fiscal period"), None)
    if hi is None:
        print("no Fiscal period header in", path, file=sys.stderr)
        return []
    hdr, ends = rows[hi], rows[hi + 1]
    get = lambda name: next((r for r in rows if r and isinstance(r[0], str) and r[0].startswith(name)), None)
    cfo, capex, fcf = get("Cash from operations"), get("Capital expenditures"), get("Free cash flow (CFO less capex)")
    out = []
    for j, h in enumerate(hdr):
        m = re.fullmatch(r"(\d{4}) Q([1-4])([AE])", str(h or ""))
        if not m:
            continue
        end = str(ends[j] or "")[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):
            continue
        c = num(cfo[j]) if cfo else None
        k = num(capex[j]) if capex else None
        f = num(fcf[j]) if fcf else None
        if f is None and c is not None and k is not None:
            f = c + k  # capex is negative in the model
        out.append({"fiscal_label": f"FY{m.group(1)} Q{m.group(2)}", "period_end": end, "status": m.group(3),
                    "cfo": c * 1e6 if c is not None else None,
                    "capex": -k * 1e6 if k is not None else None,
                    "fcf": f * 1e6 if f is not None else None})
    return out


HIST_MODEL_DIRS = [ANALYST / "phase3" / "out_models", ANALYST / "phase4" / "out_models"]


def hist_model_paths():
    out = {}
    for d in HIST_MODEL_DIRS:
        for p in glob.glob(str(d / "*" / "*_historical.xlsx")):
            out[os.path.basename(p)[:-len("_historical.xlsx")]] = p
    return out


def read_hist_model(path):
    """Quarterly cash from operations and capex from a removed company's historical workbook ("Long History"
    sheet: USD millions, capex as a positive amount)."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = list(wb["Long History"].iter_rows(values_only=True))
    wb.close()
    hi = next((i for i, r in enumerate(rows) if r and r[0] == "Line"), None)
    if hi is None:
        return []
    hdr, ends = rows[hi], rows[hi + 1]
    stop = next((i for i, r in enumerate(rows) if r and r[0] == "Source of each value"), len(rows))
    get = lambda name: next((r for r in rows[:stop] if r and r[0] == name), None)
    cfo, capex = get("Cash from operations"), get("Capital expenditures")
    out = []
    for j, h in enumerate(hdr):
        m = re.fullmatch(r"FY(\d{4}) Q([1-4])", str(h or ""))
        end = str(ends[j] or "")[:10]
        if not m or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):
            continue
        c = num(cfo[j]) if cfo else None
        k = num(capex[j]) if capex else None
        if c is None and k is None:
            continue
        out.append({"fiscal_label": f"FY{m.group(1)} Q{m.group(2)}", "period_end": end, "status": "A",
                    "cfo": c * 1e6 if c is not None else None, "capex": k * 1e6 if k is not None else None,
                    "fcf": (c - k) * 1e6 if c is not None and k is not None else None})
    return out


def filed_before_end(d, line, lab, end):
    """True when the filing cited for a value was assigned an accession number in a year before the
    period ended, which means the long-history label points at the wrong fiscal year."""
    import datetime as dt
    s = (d.get("src", {}).get(line, {}) or {}).get(lab) or ""
    m = re.search(r"\d{10}-(\d{2})-\d{6}", s)
    if not m:
        return False
    return 2000 + int(m.group(1)) < (dt.date.fromisoformat(end) + dt.timedelta(days=1)).year


def main():
    meta = json.load(open(SOURCES / "submissions_meta.json"))
    hist = {}
    for f in glob.glob(str(HIST_DIR / "*" / "history.json")):
        h = json.load(open(f))
        hist[h["ticker"]] = h
    rows, comps, diffs, dropped, hdiffs = [], [], [], [], []
    hmodels, n_hist = hist_model_paths(), 0
    stems = sorted(os.path.basename(f)[:-8] for f in glob.glob(str(LH_DIR / "*.json.gz")))
    model_only = [t for t in hist if t not in stems and (MODELS_DIR / f"{t}_3statement_analyst.xlsx").exists()]
    for stem in stems + model_only:
        recs = {}
        cik, name, ciks = None, None, []
        lhf = LH_DIR / f"{stem}.json.gz"
        if lhf.exists():
            d = json.load(gzip.open(lhf))
            cik = int(d["cik"])
            ents = d.get("entities") or []
            name = ents[0]["name"] if ents else None
            ciks = [int(e["cik"]) for e in ents if e.get("cik")]
            L = d["lines"]
            for lab in d["labels"]:
                end = d["ends"].get(lab)
                if not end:
                    continue
                c = L.get("cash_from_operations", {}).get(lab)
                k = L.get("capex", {}).get(lab)
                if filed_before_end(d, "cash_from_operations", lab, end) or filed_before_end(d, "capex", lab, end):
                    dropped.append((stem, lab, end))
                    continue
                f = c - k if c is not None and k is not None else None
                cq = cal_quarter(end)
                recs[cq] = {"fiscal_label": lab, "period_end": end, "status": "A", "cfo": c, "capex": k, "fcf": f, "source": "sec_long_history"}
        hp = hmodels.get(stem)
        if hp and lhf.exists():
            n_hist += 1
            for r in read_hist_model(hp):
                if filed_before_end(d, "cash_from_operations", r["fiscal_label"], r["period_end"]) or filed_before_end(d, "capex", r["fiscal_label"], r["period_end"]):
                    continue  # the workbook copies the long-history value, so the same label check applies
                cq = cal_quarter(r["period_end"])
                old = recs.get(cq)
                if old and old["fcf"] is not None and r["fcf"] is not None:
                    hdiffs.append((stem, cq, old["fcf"], r["fcf"]))
                if r["fcf"] is not None or old is None:
                    recs[cq] = {**r, "source": "removed_company_model"}
        h = hist.get(stem)
        mp = MODELS_DIR / f"{stem}_3statement_analyst.xlsx"
        if h is not None and mp.exists():
            cik = cik or int(h["cik"]); name = name or h["name"]
            for r in read_model(mp):
                cq = cal_quarter(r["period_end"])
                old = recs.get(cq)
                if r["status"] == "A":
                    if old and old["fcf"] is not None and r["fcf"] is not None:
                        diffs.append((stem, cq, old["fcf"], r["fcf"]))
                    # The current models carry the latest filed figures (restatements included), so they win.
                    if r["fcf"] is not None or old is None:
                        recs[cq] = {**r, "source": "model_actual"}
                elif old is None:
                    recs[cq] = {**r, "source": "model_projection"}
        sic = None
        if h is not None and h.get("sic"):
            sic = int(h["sic"])
        elif cik and str(cik) in meta and meta[str(cik)].get("sic"):
            sic = int(meta[str(cik)]["sic"])
        sector = h.get("sector") if h else None
        fin = (sector == "Financials") if sector else FIN_SIC(sic)
        if cik and cik not in ciks:
            ciks.insert(0, cik)
        comps.append({"company": stem, "cik": cik, "ciks": ";".join(map(str, ciks)), "name": name, "current_model": int(h is not None and mp.exists()),
                      "gics_sector": sector or "", "sic": sic or "", "financial": int(bool(fin))})
        for cq in sorted(recs):
            r = recs[cq]
            rows.append({"company": stem, "cik": cik, "cal_quarter": cq, **{k: r.get(k) for k in ("fiscal_label", "period_end", "status", "cfo", "capex", "fcf", "source")}})
        print(stem, len(recs), flush=True)
    with open(DERIVED / "fcf_quarterly.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with open(DERIVED / "companies.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(comps[0])); w.writeheader(); w.writerows(comps)
    big = [x for x in diffs if abs(x[2] - x[3]) > 0.05 * max(abs(x[3]), 1e8)]
    json.dump({"lh_values_dropped_label_check": len(dropped), "dropped": dropped,
               "historical_workbooks_read": n_hist, "historical_workbooks_found": len(hmodels),
               "historical_vs_long_history_overlap": len(hdiffs),
               "historical_vs_long_history_differ_over_1pct": sum(1 for x in hdiffs if abs(x[2] - x[3]) > 0.01 * max(abs(x[3]), 1e6)),
               "overlap_quarters": len(diffs), "differ_over_5pct": len(big), "examples": big[:30]},
              open(DERIVED / "fundamentals_check.json", "w"), indent=1)
    print("DONE rows", len(rows), "companies", len(comps), "overlap", len(diffs), "differ>5%", len(big))


if __name__ == "__main__":
    main()
