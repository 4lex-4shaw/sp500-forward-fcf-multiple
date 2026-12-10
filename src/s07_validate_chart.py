"""Validation against published index weights, and the chart.

Validation: data/sources/slickcharts_weights_*.csv holds the S&P 500 weights slickcharts.com published on
2026-12-09 (float-adjusted, from S&P data). The script compares them with the weights implied by this
repo's unadjusted market caps at the latest close.
Chart: outputs/sp500_pfcf_chart.png (daily series from outputs/sp500_pfcf_daily.csv; dashed where the forward
FCF window includes model projections)
"""
import csv, glob, json, statistics as st
import datetime as dt
from config import DERIVED, OUTPUTS, SOURCES


def validate():
    f = sorted(glob.glob(str(SOURCES / "slickcharts_weights_*.csv")))[-1]
    pub = {r["ticker"]: float(r["weight_pct"]) for r in csv.DictReader(open(f))}
    caps = {r["company"]: float(r["market_cap"]) for r in csv.DictReader(open(DERIVED / "caps.csv")) if r["date"] == "latest" and r["market_cap"]}
    tot = sum(caps.values())
    # slickcharts lists share classes separately; this repo counts a company once
    merge = {"GOOG": "GOOGL", "FOX": "FOXA", "NWS": "NWSA"}
    pubc = {}
    for t, w in pub.items():
        pubc[merge.get(t, t)] = pubc.get(merge.get(t, t), 0) + w
    rows = []
    for t, w in sorted(pubc.items(), key=lambda x: -x[1]):
        mine = 100 * caps[t] / tot if t in caps else None
        rows.append({"ticker": t, "published_weight_pct": w, "repo_weight_pct": mine, "ratio": mine / w if mine else None})
    with open(OUTPUTS / "validation_current_weights.csv", "w", newline="") as fo:
        wr = csv.DictWriter(fo, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
    top = [r for r in rows[:100] if r["ratio"]]
    missing = [r for r in rows if r["ratio"] is None]
    res = {"published_file": f.split("/")[-1], "top100_with_cap": len(top),
           "median_ratio_top100": st.median(r["ratio"] for r in top),
           "share_within_10pct_of_median_top100": sum(1 for r in top if abs(r["ratio"] / st.median(x["ratio"] for x in top) - 1) < 0.10) / len(top),
           "published_weight_of_members_without_cap_pct": sum(r["published_weight_pct"] for r in missing),
           "largest_members_without_cap": [(r["ticker"], r["published_weight_pct"]) for r in missing[:10]]}
    json.dump(res, open(OUTPUTS / "validation_current_weights.json", "w"), indent=1)
    print(json.dumps(res, indent=1))
    return res


def chart():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    rows = list(csv.DictReader(open(OUTPUTS / "sp500_pfcf_quarterly.csv")))
    fwd = list(csv.DictReader(open(OUTPUTS / "sp500_efcf_forward.csv")))
    summ = json.load(open(OUTPUTS / "summary.json"))
    d = [dt.date.fromisoformat(r["quarter_end"]) for r in rows]
    daily = list(csv.DictReader(open(OUTPUTS / "sp500_pfcf_daily.csv")))
    dd = [dt.date.fromisoformat(r["date"]) for r in daily]
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(12, 8.5), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    for key, color, lab in (("all", "#1f4e9c", "All members"), ("exfin", "#c0392b", "Ex-financials")):
        y = [float(r[f"{key}_p_fcf_next4q"]) for r in daily]
        real = [r["segment"] == "realized" for r in daily]
        last_real = max(i for i, x in enumerate(real) if x)
        ax.plot(dd[: last_real + 1], y[: last_real + 1], color=color, lw=1.1, label=f"{lab}: daily P / next-4Q FCF (realized FCF)")
        ax.plot(dd[last_real:], y[last_real:], color=color, lw=1.1, ls="--", label=f"{lab}: next-4Q window includes model projections")
        ty = [float(r[f"{key}_p_fcf_trailing4q"]) if r[f"{key}_p_fcf_trailing4q"] else None for r in rows]
        ax.plot(d, ty, color=color, lw=0.9, alpha=0.35, label=f"{lab}: P / trailing-4Q FCF (quarter-ends)")
        med = summ[key]["median_2010Q1_2026Q3"]
        ax.axhline(med, color=color, lw=0.8, ls=":", alpha=0.7)
        ax.text(d[0], med + 0.3, f"{lab} median {med:.1f}x", color=color, fontsize=8)
        x0 = dt.date.fromisoformat(fwd[0]["as_of_close"])
        for i, (r, mk) in enumerate(zip(fwd, ("o", "s"))):
            v = float(r[f"{key}_p_fcf_next4q"])
            xx = x0 + dt.timedelta(days=60 * (i + 1))
            ax.scatter([xx], [v], color=color, marker=mk, s=45, zorder=5)
            ax.annotate(f"{v:.1f}x", (xx, v), textcoords="offset points", xytext=(6, -3 if key == "all" else 6), fontsize=8, color=color)
    ax.scatter([], [], color="gray", marker="o", label=f"At {fwd[0]['as_of_close']} close: CY2027 eFCF")
    ax.scatter([], [], color="gray", marker="s", label="At same close: last four modeled quarters (2027Q4-2028Q3)")
    ax.set_ylabel("Market cap / FCF (x)")
    ax.set_title("S&P 500 daily price to next-four-quarters free cash flow (FCF = operating cash flow minus capex)\nForward window rolls per company on each 10-Q/10-K filing date; market cap is each member's own daily close times its latest filed share count", fontsize=10)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7.5, loc="upper left", ncol=2)
    for key, color in (("all", "#1f4e9c"), ("exfin", "#c0392b")):
        ax2.plot(d, [100 * float(r[f"{key}_coverage_cap_share"]) for r in rows], color=color, lw=1.5)
        ax2.plot(d, [100 * float(r[f"{key}_est_coverage_of_index_cap"]) for r in rows], color=color, lw=1, ls=":")
        ax2.plot(dd, [100 * float(r[f"{key}_projected_share_of_fcf"] or 0) for r in daily], color=color, lw=1, ls="--", alpha=0.8)
    ax2.set_ylabel("Percent")
    ax2.set_ylim(0, 100)
    ax2.grid(alpha=0.3)
    ax2.text(d[0], 3, "Solid: covered share of members with a market cap (quarterly). Dotted: estimated share of whole-index value (quarterly). Dashed: daily share of the forward FCF that comes from model projections.", fontsize=7)
    ax2.xaxis.set_major_locator(mdates.YearLocator(2))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.tight_layout()
    fig.savefig(OUTPUTS / "sp500_pfcf_chart.png", dpi=150)
    print("chart written")


if __name__ == "__main__":
    validate()
    chart()
