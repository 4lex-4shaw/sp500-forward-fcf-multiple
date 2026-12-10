"""S&P 500 price to next-four-quarters free cash flow, quarterly from 2010 Q1.

For quarter-end t:
  basket      = index members at t (one row per company; share classes are merged)
  numerator   = sum of members' market caps at t
  denominator = sum of the same members' FCF over calendar quarters t+1 .. t+4
A member enters both sums only if it has a market cap at t and FCF for all four forward quarters
("covered"). Realized FCF is used where filed; quarters not yet filed come from the current models'
projections, and the share of projected FCF is reported for each row.
Two versions: all members, and ex-financials (GICS Financials for current members, SIC 6000-6499 and
6700-6799 except REITs (6798) for removed members).
Also reported: trailing-four-quarter P/FCF (quarters t-3 .. t), and, at the latest close, the multiple on
calendar 2027 eFCF and on the last four quarters the models project (2027 Q4 to 2028 Q3).
Outputs: outputs/sp500_pfcf_quarterly.csv, outputs/sp500_efcf_forward.csv, outputs/summary.json
"""
import csv, json, statistics as st
from collections import defaultdict
from config import DERIVED, OUTPUTS, quarter_ends, q_add


def main():
    mem = list(csv.DictReader(open(DERIVED / "membership.csv")))
    comps = {r["company"]: r for r in csv.DictReader(open(DERIVED / "companies.csv"))}
    caps = {}
    latest_trade = None
    for r in csv.DictReader(open(DERIVED / "caps.csv")):
        if r["market_cap"]:
            caps[(r["date"], r["company"])] = float(r["market_cap"])
        if r["date"] == "latest":
            latest_trade = r["trade_date"]
    fcf = {}
    for r in csv.DictReader(open(DERIVED / "fcf_quarterly.csv")):
        if r["fcf"] not in ("", "None"):
            fcf[(r["company"], r["cal_quarter"])] = (float(r["fcf"]), r["status"])
    # Public float per company, used only to estimate how much index value the uncovered members hold.
    from config import CACHE
    import datetime as dt
    pf = defaultdict(list)
    for c, r in comps.items():
        for cik in (r["ciks"] or r["cik"] or "").split(";"):
            if not cik:
                continue
            try:
                for d, v, *_ in json.load(open(CACHE / "companyfacts" / f"{int(cik)}.json"))["pf"]:
                    if v and 1e8 <= v <= 5e12:
                        pf[c].append((d, float(v)))
            except FileNotFoundError:
                pass

    # Drop float facts more than 20x away from the company's own median (tagging scale errors).
    for c in list(pf):
        vs = sorted(v for _, v in pf[c])
        m = vs[len(vs) // 2]
        pf[c] = [(d, v) for d, v in pf[c] if m / 20 <= v <= m * 20 and (len(vs) > 1 or v <= 1e12)]

    def pf_est(c, qd):
        q = dt.date.fromisoformat(qd)
        xs = [(d, v) for d, v in pf.get(c, []) if -730 <= (dt.date.fromisoformat(d) - q).days <= 90]
        return max(xs)[1] if xs else None

    basket = defaultdict(set)
    nmem = defaultdict(int)
    for r in mem:
        nmem[r["quarter"]] += 1
        if r["company"]:
            basket[r["quarter"]].add(r["company"])

    def fwd(comp, qs):
        vals = [fcf.get((comp, q)) for q in qs]
        if any(v is None for v in vals):
            return None
        return sum(v[0] for v in vals), sum(v[0] for v in vals if v[1] == "E"), sum(1 for v in vals if v[1] == "E")

    def block(qkey, comps_in, cap_key, fwd_qs, trail_qs):
        res = {}
        qd = latest_trade if cap_key == "latest" else cap_key
        for name, keep in (("all", lambda c: True), ("exfin", lambda c: comps.get(c, {}).get("financial") != "1")):
            cs = [c for c in comps_in if keep(c)]
            capped = [c for c in cs if (cap_key, c) in caps]
            tot_cap = sum(caps[(cap_key, c)] for c in capped)
            cov_cap = cov_f = proj_f = 0.0
            ncov = 0
            for c in capped:
                f = fwd(c, fwd_qs)
                if f:
                    cov_cap += caps[(cap_key, c)]; cov_f += f[0]; proj_f += f[1]; ncov += 1
            t_cap = t_f = 0.0
            for c in capped:
                f = fwd(c, trail_qs) if trail_qs else None
                if f:
                    t_cap += caps[(cap_key, c)]; t_f += f[0]
            nocap = [c for c in cs if (cap_key, c) not in caps]
            est = [pf_est(c, qd) for c in nocap]
            est_missing = sum(x for x in est if x)
            res[name] = {
                "members": len(cs), "members_with_cap": len(capped), "members_covered": ncov,
                "members_no_cap_no_float": sum(1 for x in est if not x),
                "est_cap_of_members_without_cap_tn": est_missing / 1e12,
                "est_coverage_of_index_cap": cov_cap / (tot_cap + est_missing) if tot_cap else None,
                "cap_total_known_tn": tot_cap / 1e12, "cap_covered_tn": cov_cap / 1e12,
                "fcf_next4q_covered_bn": cov_f / 1e9,
                "p_fcf_next4q": cov_cap / cov_f if cov_f > 0 else None,
                "projected_share_of_fcf": proj_f / cov_f if cov_f else None,
                "coverage_cap_share": cov_cap / tot_cap if tot_cap else None,
                "p_fcf_trailing4q": t_cap / t_f if t_f > 0 else None,
            }
        return res

    rows = []
    for cq, qd in quarter_ends((2010, 1), (2026, 3)):
        fq = [q_add(cq, i) for i in range(1, 5)]
        tq = [q_add(cq, -i) for i in range(0, 4)]
        b = block(cq, basket[cq], qd, fq, tq)
        row = {"quarter": cq, "quarter_end": qd, "index_members": nmem[cq], "forward_quarters": f"{fq[0]}-{fq[-1]}"}
        for name in ("all", "exfin"):
            for k, v in b[name].items():
                row[f"{name}_{k}"] = v
        row["segment"] = "realized" if not b["all"]["projected_share_of_fcf"] else "partly projected"
        rows.append(row)
    # latest close: quarter in progress is 2026 Q4, so next four quarters are calendar 2027
    cur_q = "2026Q4"
    cur_basket = basket[cur_q]
    fwd_rows = []
    for label, qs in (("CY2027 (2027Q1-2027Q4)", ["2027Q1", "2027Q2", "2027Q3", "2027Q4"]),
                      ("Last four modeled quarters (2027Q4-2028Q3)", ["2027Q4", "2028Q1", "2028Q2", "2028Q3"])):
        b = block(cur_q, cur_basket, "latest", qs, ["2025Q4", "2026Q1", "2026Q2", "2026Q3"])
        r = {"window": label, "as_of_close": latest_trade}
        for name in ("all", "exfin"):
            for k, v in b[name].items():
                r[f"{name}_{k}"] = v
        fwd_rows.append(r)
    OUTPUTS.mkdir(exist_ok=True)
    for fn, data in (("sp500_pfcf_quarterly.csv", rows), ("sp500_efcf_forward.csv", fwd_rows)):
        with open(OUTPUTS / fn, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0])); w.writeheader()
            for r in data:
                w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()})
    summ = {"as_of_close": latest_trade}
    for name in ("all", "exfin"):
        s = [r[f"{name}_p_fcf_next4q"] for r in rows if r[f"{name}_p_fcf_next4q"]]
        lo = min(rows, key=lambda r: r[f"{name}_p_fcf_next4q"] or 1e9)
        hi = max(rows, key=lambda r: r[f"{name}_p_fcf_next4q"] or 0)
        summ[name] = {"median_2010Q1_2026Q3": st.median(s), "min": [lo["quarter"], lo[f"{name}_p_fcf_next4q"]],
                      "max": [hi["quarter"], hi[f"{name}_p_fcf_next4q"]],
                      "latest_quarter_end": [rows[-1]["quarter"], rows[-1][f"{name}_p_fcf_next4q"], rows[-1][f"{name}_projected_share_of_fcf"]],
                      "coverage_cap_share_min_median_max": [min(r[f"{name}_coverage_cap_share"] for r in rows), st.median(r[f"{name}_coverage_cap_share"] for r in rows), max(r[f"{name}_coverage_cap_share"] for r in rows)],
                      "est_coverage_of_index_cap_min_median_max": [min(r[f"{name}_est_coverage_of_index_cap"] for r in rows), st.median(r[f"{name}_est_coverage_of_index_cap"] for r in rows), max(r[f"{name}_est_coverage_of_index_cap"] for r in rows)],
                      "coverage_by_year_start": {r["quarter"]: [round(r[f"{name}_coverage_cap_share"], 3), round(r[f"{name}_est_coverage_of_index_cap"], 3)] for r in rows if r["quarter"].endswith("Q1")},
                      "at_latest_close": {r["window"]: {"p_fcf": r[f"{name}_p_fcf_next4q"], "efcf_bn": r[f"{name}_fcf_next4q_covered_bn"], "covered_cap_tn": r[f"{name}_cap_covered_tn"], "coverage_cap_share": r[f"{name}_coverage_cap_share"], "est_coverage_of_index_cap": r[f"{name}_est_coverage_of_index_cap"], "trailing_p_fcf": r[f"{name}_p_fcf_trailing4q"], "members_covered": r[f"{name}_members_covered"]} for r in fwd_rows}}
    json.dump(summ, open(OUTPUTS / "summary.json", "w"), indent=1)
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
